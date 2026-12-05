import random
import re
from collections import defaultdict
from dataclasses import dataclass
import sys

from loguru import logger

logger.add(sys.stderr, level="INFO")

def strip_inline_comment(line):
    in_quote = False
    quote_char = ""

    for index, char in enumerate(line):
        if char in ("'", '"') and (index == 0 or line[index - 1] != "\\"):
            if not in_quote:
                in_quote = True
                quote_char = char
            elif char == quote_char:
                in_quote = False
                quote_char = ""
        elif char == "#" and not in_quote:
            return line[:index]

    return line


def parse_grammar(path):
    productions = defaultdict(list)
    alternatives = []

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = strip_inline_comment(raw_line).strip()
        if not line or "->" not in line:
            continue

        lhs, rhs_text = line.split("->", 1)
        lhs = lhs.strip()
        alternatives = rhs_text.split("|")

        for alternative in alternatives:
            rhs = []
            for match in re.finditer(r"'([^']*)'|\"([^\"]*)\"|([A-Za-zÀ-ỹ_][A-Za-zÀ-ỹ0-9_.-]*)", alternative):
                rhs.append(match.group(1) if match.group(1) is not None else
                           match.group(2) if match.group(2) is not None else
                           match.group(3))
            if rhs:
                productions[lhs].append(tuple(rhs))

    return dict(productions)


def tokenize_sentence(sentence):
    sentence = sentence.strip()
    sentence = re.sub(r"[?!.,;:]+$", "", sentence)

    ### Add space to token LO.Number.Number: L.O.12.5 -> L.O 12 5
    sentence = re.sub(r"L\.O(\.\d+)+", lambda m: "L.O " + " ".join(x[1:] for x in re.findall(r"\.\d+", m.group(0))), sentence)
    
    ### Replace slashes with " hay " to handle alternatives in queries
    sentence = re.sub(r"/", " hay ", sentence)

    sentence = sentence.replace("\n", " ")
    normalized = re.findall(r"\S+", sentence)
    return normalized


def terminal_matches(token, terminal):
    if terminal == "#NUM#":
        return bool(re.fullmatch(r"\d+", token))

    return token.casefold() == terminal.casefold()


def phrase_matches(tokens, position, terminal):
    terminal_words = terminal.split()
    if len(terminal_words) == 1:
        return terminal_matches(tokens[position], terminal)

    end = position + len(terminal_words)
    if end > len(tokens):
        return False

    actual = " ".join(tokens[position:end])
    return actual.casefold() == terminal.casefold()


@dataclass(frozen=True)
class EarleyState:
    lhs: str
    rhs: tuple
    dot: int = 0
    start: int = 0
    children: tuple = ()

    def next_symbol(self):
        if self.dot < len(self.rhs):
            return self.rhs[self.dot]
        return None

    def key(self):
        return self.lhs, self.rhs, self.dot, self.start, self.children


def is_nonterminal(symbol, productions):
    return symbol in productions


def earley_parse(tokens, productions, start_symbol="S"):
    chart = [set() for _ in range(len(tokens) + 1)]
    chart[0].add(EarleyState(start_symbol, tuple(), 0, 0))

    for index in range(len(tokens) + 1):
        agenda = list(chart[index])
        state_index = 0

        while state_index < len(agenda):
            state = agenda[state_index]
            next_symbol = state.next_symbol()

            if next_symbol is not None:
                if is_nonterminal(next_symbol, productions):
                    before = len(chart[index])
                    for rhs in productions[next_symbol]:
                        candidate = EarleyState(next_symbol, rhs, 0, index)
                        if candidate not in chart[index]:
                            chart[index].add(candidate)
                            agenda.append(candidate)
                    if len(chart[index]) != before:
                        pass
                else:
                    end = index
                    if end < len(tokens):
                        matched_end = None

                        if next_symbol == "#NUM#":
                            if re.fullmatch(r"\d+", tokens[index]):
                                matched_end = index + 1
                        else:
                            words = next_symbol.split()
                            if phrase_matches(tokens, index, next_symbol):
                                matched_end = index + len(words)

                        if matched_end is not None:
                            words = " ".join(tokens[index:matched_end])
                            advanced = EarleyState(
                                state.lhs,
                                state.rhs,
                                state.dot + 1,
                                state.start,
                                state.children + (("TOKEN", words),),
                            )
                            if advanced not in chart[matched_end]:
                                chart[matched_end].add(advanced)
            elif index >= state.start:
                for waiting in list(chart[state.start]):
                    waiting_symbol = waiting.next_symbol()
                    if waiting_symbol == state.lhs:
                        completed = EarleyState(
                            waiting.lhs,
                            waiting.rhs,
                            waiting.dot + 1,
                            waiting.start,
                            waiting.children + (
                                ("NODE", state.lhs, state.children),
                            ),
                        )
                        if completed not in chart[index]:
                            chart[index].add(completed)
                            agenda.append(completed)
                            if index == len(tokens):
                                agenda.append(completed)

            state_index += 1

    starts = tuple(
        EarleyState(start_symbol, rhs, len(rhs), 0)
        for rhs in ()
    )
    del starts

    for state in chart[len(tokens)]:
        if state.lhs == start_symbol and state.dot == len(state.rhs) and state.start == 0:
            if state.rhs:
                return ("NODE", state.lhs, state.children)

    return None


def earley_parse_with_production(tokens, productions, start_symbol="S"):
    chart = [set() for _ in range(len(tokens) + 1)]
    chart[0].add(EarleyState(start_symbol, productions[start_symbol][0], 0, 0))

    for index in range(len(tokens) + 1):
        agenda = list(chart[index])
        state_index = 0

        while state_index < len(agenda):
            state = agenda[state_index]
            next_symbol = state.next_symbol()

            if next_symbol is not None:
                if is_nonterminal(next_symbol, productions):
                    for rhs in productions[next_symbol]:
                        candidate = EarleyState(next_symbol, rhs, 0, index)
                        if candidate not in chart[index]:
                            chart[index].add(candidate)
                            agenda.append(candidate)
                else:
                    if index < len(tokens):
                        matched_end = None
                        if next_symbol == "#NUM#":
                            if re.fullmatch(r"\d+", tokens[index]):
                                matched_end = index + 1
                        elif phrase_matches(tokens, index, next_symbol):
                            matched_end = index + len(next_symbol.split())

                        if matched_end is not None:
                            words = " ".join(tokens[index:matched_end])
                            advanced = EarleyState(
                                state.lhs,
                                state.rhs,
                                state.dot + 1,
                                state.start,
                                state.children + (("TOKEN", words),),
                            )
                            if advanced not in chart[matched_end]:
                                chart[matched_end].add(advanced)
            elif state.dot == len(state.rhs):
                for waiting in list(chart[state.start]):
                    waiting_symbol = waiting.next_symbol()
                    if waiting_symbol == state.lhs:
                        completed = EarleyState(
                            waiting.lhs,
                            waiting.rhs,
                            waiting.dot + 1,
                            waiting.start,
                            waiting.children + (("NODE", state.lhs, state.children),),
                        )
                        if completed not in chart[index]:
                            chart[index].add(completed)
                            agenda.append(completed)

            state_index += 1

    for state in chart[len(tokens)]:
        if state.lhs == start_symbol and state.dot == len(state.rhs) and state.start == 0:
            return ("NODE", state.lhs, state.children)
    return None


def earley_parse_all(tokens, productions, start_symbol="S", diagnostics=None):
    if diagnostics is None:
        diagnostics = {}

    diagnostics.setdefault("farthest_position", 0)
    diagnostics.setdefault("expected_terminals", [])
    diagnostics.setdefault("active_states", [])
    diagnostics.setdefault("lexical_mismatches", [])

    chart = [set() for _ in range(len(tokens) + 1)]

    for rhs in productions[start_symbol]:
        chart[0].add(EarleyState(start_symbol, rhs, 0, 0))

    for index in range(len(tokens) + 1):
        agenda = list(chart[index])
        state_index = 0

        while state_index < len(agenda):
            state = agenda[state_index]
            next_symbol = state.next_symbol()

            if next_symbol is not None:
                if is_nonterminal(next_symbol, productions):
                    for rhs in productions[next_symbol]:
                        candidate = EarleyState(next_symbol, rhs, 0, index)
                        if candidate not in chart[index]:
                            chart[index].add(candidate)
                            agenda.append(candidate)
                elif index < len(tokens):
                    terminal_is_match = False
                    matched_end = None
                    if next_symbol == "#NUM#":
                        if re.fullmatch(r"\d+", tokens[index]):
                            matched_end = index + 1
                    elif phrase_matches(tokens, index, next_symbol):
                        matched_end = index + len(next_symbol.split())

                    if matched_end is not None:
                        terminal_is_match = True
                        words = " ".join(tokens[index:matched_end])
                        advanced = EarleyState(
                            state.lhs,
                            state.rhs,
                            state.dot + 1,
                            state.start,
                            state.children + (("TOKEN", words),),
                        )
                        if advanced not in chart[matched_end]:
                            chart[matched_end].add(advanced)
                            if matched_end > diagnostics["farthest_position"]:
                                diagnostics["farthest_position"] = matched_end
                    elif not terminal_is_match:
                        expected = next(
                            (
                                item for item in diagnostics["expected_terminals"]
                                if item["position"] == index and item["terminal"] == next_symbol
                            ),
                            None,
                        )
                        if expected is None:
                            diagnostics["expected_terminals"].append({
                                "position": index,
                                "terminal": next_symbol,
                                "from": state.lhs,
                            })

                        if index >= diagnostics["farthest_position"]:
                            rhs_items = list(state.rhs)
                            rhs_items.insert(state.dot, "•")
                            active = f"{state.lhs} -> {' '.join(rhs_items)}"
                            if active not in diagnostics["active_states"]:
                                diagnostics["active_states"].append(active)
            else:
                completed_node = ("NODE", state.lhs, state.children)
                for waiting in list(chart[state.start]):
                    waiting_symbol = waiting.next_symbol()
                    if waiting_symbol == state.lhs:
                        completed = EarleyState(
                            waiting.lhs,
                            waiting.rhs,
                            waiting.dot + 1,
                            waiting.start,
                            waiting.children + (completed_node,),
                        )
                        if completed not in chart[index]:
                            chart[index].add(completed)
                            agenda.append(completed)

            state_index += 1

    for state in chart[len(tokens)]:
        if state.lhs == start_symbol and state.dot == len(state.rhs) and state.start == 0:
            return ("NODE", state.lhs, state.children)
    return None


def format_tree(node, indent=0):
    if node[0] == "TOKEN":
        return " " * indent + node[1]
    if node[0] == "NODE":
        lines = [" " * indent + "(" + node[1]]
        for child in node[2]:
            lines.append(format_tree(child, indent + 2))
        lines.append(" " * indent + ")")
        return "\n".join(lines)
    return ""


def is_terminal(symbol, productions):
    return symbol not in productions


def generate_sentence(productions, symbol="S", limit=30, seed=2026):
    random.seed(seed)
    samples = set()

    def expand(current, remaining_depth):
        if remaining_depth <= 0:
            return []
        if is_terminal(current, productions):
            if current == "#NUM#":
                return [str(random.randint(0, 12))]
            return [current]

        if current not in productions:
            return []

        rhs_options = productions[current]
        chosen = rhs_options[random.randrange(len(rhs_options))]
        words = []
        for item in chosen:
            expanded = expand(item, remaining_depth - 1)
            if not expanded:
                return []
            words.extend(expanded)
        return words

    attempts = 0
    while len(samples) < limit and attempts < limit * 30:
        attempts += 1
        words = expand("S", 12)
        if words:
            sentence = " ".join(words).strip()
            sentence = re.sub(r"\s+([,.?!])", r"\1", sentence)
            if not sentence.endswith("?"):
                sentence += "."
            if sentence:
                samples.add(sentence)

    return sorted(samples)


def read_evaluation_queries(path):
    queries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^(Q\d+)\s*\|\s*(.*?)\s*\|\s*([A-Z_]+)\s*\|\s*(.+)$", line)
        if match:
            queries.append({
                "id": match.group(1),
                "query": match.group(2),
                "intent": match.group(3),
                "entity": match.group(4),
            })
    return queries
