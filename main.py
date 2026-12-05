import sys
from pathlib import Path
from loguru import logger as log
from src.parser import parse_grammar, generate_sentence, read_evaluation_queries, tokenize_sentence, earley_parse_all, format_tree
ROOT = Path(__file__).resolve().parent
GRAMMAR_PATH = ROOT / "output" / "grammar.txt"
SAMPLES_PATH = ROOT / "output" / "samples.txt"
RESULTS_PATH = ROOT / "output" / "parse-results.txt"
QUERIES_PATH = ROOT / "data" / "sample_queries.txt"



def generate_outputs():
    productions = parse_grammar(GRAMMAR_PATH)
    if "S" not in productions:
        raise RuntimeError("Grammar is missing the start symbol S.")

    samples = generate_sentence(productions)
    SAMPLES_PATH.write_text(
        "\n".join(f"{index + 1:03d} | {sentence}" for index, sentence in enumerate(samples)) + "\n",
        encoding="utf-8",
    )

    queries = read_evaluation_queries(QUERIES_PATH)
    lines = [
        "COURSE ASSISTANT - PARSE RESULTS",
        "===============================",
        "",
    ]

    valid_count = 0
    invalid_count = 0
    for item in queries:
        tokens = tokenize_sentence(item["query"])
        log.info(f"List of tokens for query '{item['id']}': {tokens}")
        diagnostics = {}
        tree = earley_parse_all(tokens, productions, diagnostics=diagnostics)
        if tree is None:
            status = "INVALID"
            invalid_count += 1
            lines.append(f"{item['id']} | {item['query']}")
            lines.append(f"Status: {status}")
            lines.append("Reason: The sentence is not derivable from the CFG in output/grammar.txt.")

            position = diagnostics["farthest_position"]
            lines.append(f"Farthest position: {position}/{len(tokens)}")

            if position < len(tokens):
                lines.append(f"Stopped at token [{position}]: '{tokens[position]}'")
            else:
                lines.append("Stopped at token: end of sentence")

            relevant = [
                entry for entry in diagnostics["expected_terminals"]
                if entry["position"] == position
            ]
            if relevant:
                terminals = sorted({entry["terminal"] for entry in relevant})
                sources = sorted({entry["from"] for entry in relevant})
                lines.append("Expected terminal(s): " + ", ".join(repr(value) for value in terminals))
                lines.append("Required from state(s): " + ", ".join(sorted(sources)))

                stopped = tokens[position] if position < len(tokens) else None
                if stopped:
                    lines.append(f"Mismatch: '{stopped}' does not match any terminal available at this Earley chart position.")

            if diagnostics["active_states"]:
                lines.append("Active production(s):")
                for state in diagnostics["active_states"][-8:]:
                    lines.append("  " + state)
            log.error(
                f"[INVALID] {item['id']} | farthest={diagnostics['farthest_position']}/{len(tokens)}"
            )
            log.error(f"Query: {item['query']}")
        else:
            status = "VALID"
            valid_count += 1
            lines.append(f"{item['id']} | {item['query']}")
            lines.append(f"Status: {status}")
            lines.append("Parse tree:")
            lines.append(format_tree(tree))
            log.info(f"[VALID] {item['id']}")
        lines.append("")

    lines.insert(3, f"Valid: {valid_count}")
    lines.insert(4, f"Invalid: {invalid_count}")
    lines.insert(5, "")
    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(f"Generated {len(samples)} valid sentences in {SAMPLES_PATH}")
    print(f"Parsed {len(queries)} evaluation cases in {RESULTS_PATH}")
    print(f"Valid: {valid_count}, Invalid: {invalid_count}")


def main():
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")
    generate_outputs()


if __name__ == "__main__":
    main()
