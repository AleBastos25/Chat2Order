import argparse
import json
import sys
from pathlib import Path

from .pipeline import plot_graph, run


def main() -> None:
    parser = argparse.ArgumentParser(description="Receipt validation (always uses a model PDF)")
    parser.add_argument("--model", type=Path, metavar="PDF", help="Model PDF (template)")
    parser.add_argument("--plot", action="store_true", help="Plot PDF with graph overlay")
    parser.add_argument("--plot-output", type=Path, help="Save plot to file (with --plot)")
    parser.add_argument("pdf_path", type=Path, nargs="+", help="Candidate PDF(s) to validate")
    args = parser.parse_args()

    if args.plot:
        if len(args.pdf_path) != 1:
            parser.error("--plot requires exactly one pdf_path")
        pdf = args.pdf_path[0]
        if not pdf.exists():
            print(json.dumps({"error": f"File not found: {pdf}"}, indent=2), file=sys.stderr)
            sys.exit(1)
        try:
            plot_graph(pdf, args.plot_output)
        except Exception as e:
            print(json.dumps({"error": str(e)}, indent=2), file=sys.stderr)
            sys.exit(1)
        return

    if not args.model:
        parser.error("--model is required for validation")
    if not args.model.exists():
        print(json.dumps({"error": f"Model file not found: {args.model}"}, indent=2), file=sys.stderr)
        sys.exit(1)

    out_dir = Path("data/receipts/outputs")
    out_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for pdf_path in args.pdf_path:
        if not pdf_path.exists():
            results.append({"pdf": str(pdf_path), "error": "File not found"})
            continue
        try:
            out = run(args.model, pdf_path)
            results.append({"pdf": str(pdf_path), "result": out})
            out_file = out_dir / f"{pdf_path.stem}.json"
            out_file.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
        except Exception as e:
            results.append({"pdf": str(pdf_path), "error": str(e)})

    if len(results) == 1:
        r = results[0]
        if "error" in r:
            print(json.dumps({"error": r["error"]}, indent=2), file=sys.stderr)
            sys.exit(1)
        print(json.dumps(r["result"], indent=2, default=str))
    else:
        summary_file = out_dir / "results.json"
        summary_file.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
        print(json.dumps(results, indent=2, default=str))
        if any("error" in r for r in results):
            sys.exit(1)


if __name__ == "__main__":
    main()
