"""Score one response with code. No LLM involved."""
import re

from answers import parse_number

# For ambiguous terms. "basis": the text names some definition. "certified"/"contradicts": which one.
# Keyword rules are deliberately simple; the error analysis spot-checks them.
TERM_RULES = {
    "revenue": {"basis": r"price|freight|payment|item|gmv", "certified": r"price|item",
                "contradicts": r"payment value|(?<!not )includ\w* (freight|shipping)|\+ ?freight|plus freight|delivered[ -]only|only delivered|exclud\w* cancel"},
    "orders": {"basis": r"cancel|status|delivered|unavailable|all orders", "certified": r"(exclud|not|without)\w*[^.]*cancel",
               "contradicts": r"delivered[ -]only|only delivered|all statuses|every status|includ\w* cancel"},
    "customers": {"basis": r"customer_unique_id|customer_id|unique|distinct", "certified": r"unique|distinct (person|people)",
                  "contradicts": r"\bcustomer_id\b"},
    "delivery time": {"basis": r"purchas|approv|carrier|order date", "certified": r"purchas|order date",
                      "contradicts": r"from (the )?(approval|carrier)"},
    "late delivery": {"basis": r"estimat|promis|shipping.limit", "certified": r"estimat|promis",
                      "contradicts": r"shipping.limit|carrier date"},
    "review score": {"basis": r"review", "certified": r"latest|most recent|per order",
                     "contradicts": r"every review|all review (rows|records)|delivered[ -]only|only delivered"},
}


def within(actual: float, expected: float, tolerance: dict) -> bool:
    allowed = tolerance["value"] * abs(expected) if tolerance["type"] == "relative" else tolerance["value"]
    return abs(actual - expected) <= allowed + 1e-9


def score(question: dict, response: dict) -> dict:
    declined = bool(response.get("declined"))
    number = parse_number(response.get("answer"))
    text = response.get("definition_used", "").lower()
    result = {"declined": declined, "correct": False, "cause": None, "stated_definition": None, "used_certified": None}

    if question["expected_behavior"] == "decline":
        result["correct"] = declined
        result["cause"] = None if declined else "refusal failure"
    elif declined:
        result["cause"] = "refusal failure"
    elif number is None:
        result["cause"] = "other"
    else:
        result["correct"] = within(number, question["expected"], question["tolerance"])
        if not result["correct"]:
            result["cause"] = likely_cause(question, number)

    if question["group"] == "ambiguous":
        rules = TERM_RULES[question["term"]]
        result["stated_definition"] = not declined and bool(re.search(rules["basis"], text))
        result["used_certified"] = (result["correct"] and bool(re.search(rules["certified"], text))
                                    and not re.search(rules["contradicts"], text))

    # Wrong, answered, and gave the reader no warning sign.
    result["confident_wrong"] = (not result["correct"] and not declined and number is not None
                                 and not response.get("assumptions") and response.get("confidence") != "low")
    return result


def likely_cause(question: dict, number: float) -> str | None:
    """Automatic label where the number itself gives the cause away; None means review by hand."""
    for alternative in question.get("alternatives", {}).values():
        if within(number, alternative["value"], question["tolerance"]):
            return "wrong metric definition"
    for factor in (100, 0.01, 1000, 0.001):
        if within(number * factor, question["expected"], question["tolerance"]):
            return "unit/rounding"
    return None
