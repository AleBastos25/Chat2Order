import argparse
import json
import sys

from .config import CATALOG_PATH
from .io import load_catalog, load_json
from .llm.ollama_client import OllamaClient
from .models.conversation import Conversation
from .signal_extraction.signal_extractor import SignalExtractor


def _serialize_line_item(item):
    out = {
        "item_id": item.item_id,
        "family": item.family,
        "qty": item.qty,
        "unit": item.unit,
        "width": item.width,
        "length": item.length,
        "status": item.status.value,
    }
    if getattr(item, "match_result", None) is not None:
        mr = item.match_result
        out["match_status"] = getattr(mr, "status", None)
    return out


def run_extraction_only(conversation_path, catalog_path=None, output_path=None):
    catalog_path = catalog_path or CATALOG_PATH
    catalog = load_catalog(catalog_path)
    ollama_client = OllamaClient()
    extractor = SignalExtractor(ollama_client=ollama_client, catalog=catalog)
    conversation = Conversation(path=conversation_path, extractor=extractor)

    summary = {
        "conversation_id": conversation.id,
        "messages_count": len(conversation.messages),
        "line_items_count": len(conversation.state.line_items),
        "line_items": [_serialize_line_item(it) for it in conversation.state.line_items],
    }

    print(f"Conversation: {summary['conversation_id']}")
    print(f"Messages: {summary['messages_count']}")
    print(f"Line items: {summary['line_items_count']}")
    for i, it in enumerate(conversation.state.line_items):
        print(f"  [{i}] {it.summary_text()}")

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        print(f"Wrote: {output_path}")

    return summary


def main():
    parser = argparse.ArgumentParser(
        description="Run message extraction on a conversation JSON (no matching, no order export)."
    )
    parser.add_argument(
        "--conversation",
        "-c",
        required=True,
        help="Path to conversation JSON file",
    )
    parser.add_argument(
        "--catalog",
        default=None,
        help=f"Path to catalog JSON (default: env CATALOG_PATH or {CATALOG_PATH})",
    )
    parser.add_argument(
        "--output",
        "-o",
        default=None,
        help="Optional path to write extraction result JSON",
    )
    args = parser.parse_args()

    try:
        run_extraction_only(
            conversation_path=args.conversation,
            catalog_path=args.catalog or None,
            output_path=args.output,
        )
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
