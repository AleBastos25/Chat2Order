from pathlib import Path

from .io import load_catalog
from .llm.ollama_client import OllamaClient
from .matching import CatalogMatcher
from .models.conversation import Conversation
from .models.order_result import OrderResult
from .signal_extraction.signal_extractor import SignalExtractor


def run(catalog_path: str, conversation_path: str) -> OrderResult:
    """
    Run the full pipeline on a conversation loaded from path.
    """
    ollama_client = OllamaClient()
    catalog = load_catalog(catalog_path)
    extractor = SignalExtractor(ollama_client=ollama_client, catalog=catalog)
    matcher = CatalogMatcher(catalog)
    
    # Extract mentions for each message
    conversation = Conversation(path=conversation_path, extractor=extractor)
    buyer_text = "\n".join(
        m.normalized_text or m.raw_text
        for m in conversation.messages
        if getattr(m, "direction", "") == "inbound"
    )
    for item in conversation.state.line_items:
        item.match_result = matcher.match(item, source_text=buyer_text or None)

    order_result = OrderResult.from_conversation(
        conversation,
        currency=catalog.get("currency", "MXN"),
    )

    output_path = Path(conversation_path).parent.parent / "output" / (Path(conversation_path).stem + ".json")
    order_result.export_to_path(output_path)

    return order_result
