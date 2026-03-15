import re
import uuid
from typing import List

from ..config import ALIAS_MIN_COUNT, ALIASES_PATH, ALLOW_UNVERIFIED_MENTIONS
from ..enums import ProductAction
from ..models.line_item import LineItem
from ..models.message import Message
from ..models.product_mention import ProductMention
from ..io import get_catalog_units, get_products_summary, load_json
from .anti_hallucination import verify_mention
from .schemas import parse_llm_response


SYSTEM_PROMPT = (
    "You extract product mentions from a single buyer message in a commerce chat. "
    "Context: cart state + last seller message (use only to understand focus). "
    "Extract from THIS message only. Fill qty, width, length, unit, family when present in the text. "
    "Actions: add = new product; update = buyer adds/alters info on focused item (answers, clarifications). "
    "Do not invent; extract only what appears in the message. "
    "Examples (es): "
    '"De 1.37x50" -> {"width":1.37,"length":50,"action":"update"}; '
    '"5 rollos" -> {"qty":5,"unit":"rollos","action":"update"}; '
    '"micro 1.37x50, 5 rollos" -> {"family":"microperforado","qty":5,"width":1.37,"length":50,"unit":"rollos","action":"add"}. '
    "Output ONLY valid JSON: "
    '{"mentions":[{"family":string|null,"qty":number|null,"unit":string|null,'
    '"width":number|null,"length":number|null,'
    '"action":"add"|"update"|"confirm"|"cancel"|"other"}]}.'
)


class SignalExtractor:
    """Hybrid extractor using light regex and a local LLM."""

    def __init__(self, ollama_client, catalog):
        self.ollama_client = ollama_client
        self.catalog = catalog


    def _build_prompt(
        self,
        context_seller: str,
        context_cart: str,
        buyer_block_text: str,
        families_str: str,
    ) -> str:
        return (
            f"Families: {families_str}\n\n"
            f"Cart: {context_cart}\n\n"
            f"Last seller message: {context_seller or '(none)'}\n\n"
            f"Buyer message to extract: {buyer_block_text}\n\n"
            "Extract from this message. Return ONLY valid JSON: {\"mentions\":[...]}. "
            "Do not invent; extract only what appears in the buyer messages."
        )

    def _map_action(self, action_str):
        try:
            return ProductAction(action_str)
        except Exception:
            return ProductAction.OTHER

    def extract(
        self,
        seller_block: str,
        buyer_block_messages: List[Message],
        active_items: List[LineItem],
    ) -> List[ProductMention]:
        """Extract product mentions from buyer block using cart + seller context."""
        text = buyer_block_text = "\n".join(m.normalized_text or m.raw_text for m in buyer_block_messages)
        context_cart = "\n".join(item.summary_text() for item in active_items) or "(empty)"
        families_str = "; ".join(get_products_summary(self.catalog))

        prompt = self._build_prompt(
            context_seller=seller_block,
            context_cart=context_cart,
            buyer_block_text=buyer_block_text,
            families_str=families_str,
        )

        raw = self.ollama_client.generate(prompt, SYSTEM_PROMPT)
        if not raw:
            return []

        payloads = parse_llm_response(raw)
        if payloads is None:
            return []

        units_lower = {u.lower() for u in get_catalog_units(self.catalog)}
        for p in payloads:
            f = p.get("family")
            if f and str(f).strip().lower() in units_lower:
                p["family"] = None

        dim_span = (0, 0)
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*[xX×]\s*(\d+(?:[.,]\d+)?)", text)
        if m:
            dim_span = (m.start(), m.end())
        for p in payloads:
            if p.get("qty") is None and p.get("action") in ("add", "update"):
                for mo in re.finditer(r"\d+(?:[.,]\d+)?", text):
                    if dim_span[0] <= mo.start() < dim_span[1]:
                        continue
                    try:
                        v = float(mo.group(0).replace(",", "."))
                        if v >= 1 and v == int(v):
                            p["qty"] = float(int(v))
                            break
                    except (ValueError, TypeError):
                        pass
                if p.get("qty") is not None:
                    break

        first_msg_id = buyer_block_messages[0].message_id if buyer_block_messages else ""
        aliases_data = load_json(ALIASES_PATH)
        mentions = []
        for payload in payloads:
            valid, field_evidences, learned_fields, overrides = verify_mention(
                payload=payload,
                buyer_block_text=buyer_block_text,
                catalog=self.catalog,
                message_id=first_msg_id,
                allow_unverified=ALLOW_UNVERIFIED_MENTIONS,
                aliases_data=aliases_data,
                aliases_path=ALIASES_PATH,
                min_count=ALIAS_MIN_COUNT,
            )
            if not valid:
                continue
            action = self._map_action(payload.get("action"))
            family = overrides.get("family", payload.get("family"))
            mention = ProductMention(
                mention_id=uuid.uuid4().hex,
                source_message_id=first_msg_id,
                family=family,
                qty=payload.get("qty"),
                unit=payload.get("unit"),
                width=payload.get("width"),
                length=payload.get("length"),
                action=action,
                field_evidences=field_evidences or None,
                learned_fields=learned_fields if learned_fields else None,
            )
            mentions.append(mention)

        return mentions
