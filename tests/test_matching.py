"""Routing of typed questions. tests/ask_paraphrases.csv holds typical wordings with the topic they should reach."""

import csv
from pathlib import Path

import pandas as pd
import pytest

from dashboard import data
from dashboard.assistant import COMMAND, TOPICS, LocalAssistant
from dashboard.matching import Matcher

QUESTIONS = list(csv.DictReader((Path(__file__).parent / "ask_paraphrases.csv").open(encoding="utf-8")))


@pytest.fixture
def ask(monkeypatch):
    """Routing only: the names it needs, and replies that say which topic answered."""
    monkeypatch.setattr(data, "inventory", lambda: pd.DataFrame(
        {"productid": [1, 2], "name": ["Helmet", "Road Bottle"], "category": ["Accessories", "Bikes"]}))
    return LocalAssistant()


def route(assistant, question, role):
    """The topic that answers, 'read_only', or 'unclear' when the user is asked to rephrase."""
    text = question.lower()
    if COMMAND.match(text):
        return "read_only"
    _, customer, _, rest = assistant._entities(text)
    found = assistant.match(rest, customer is not None)
    return found[0].key if len(found) == 1 else "unclear"


def test_paraphrases_reach_the_right_topic(ask):
    routed = [(q["question"], q["expected"], route(ask, q["question"], q["role"])) for q in QUESTIONS]
    wrong = [r for r in routed if r[2] != r[1] and r[2] != "unclear"]
    right = sum(r[1] == r[2] for r in routed)
    assert right / len(routed) >= 0.95, [r for r in routed if r[1] != r[2]]
    assert len(wrong) / len(routed) <= 0.02, wrong           # asking to rephrase is acceptable, a wrong topic is not


def test_every_phrasing_reaches_its_own_topic(ask):
    for topic in TOPICS:
        for phrase in topic.phrasings:
            _, customer, _, rest = ask._entities(phrase.lower())
            assert topic in ask.match(rest, customer is not None), phrase


@pytest.mark.parametrize("question", ["what is the stock price of Apple", "what's the weather in Cairo tomorrow", "tell me a joke",
                                      "what time is it", "", "?!", "how do I bake bread", "x" * 5000])
def test_unknown_questions_get_no_figure_and_no_source(ask, question):
    answer = ask.answer(question, "planner")
    assert not answer.understood and answer.source is None and "rephrase" in answer.text


def test_a_question_between_two_topics_offers_both(ask):
    answer = ask.answer("warnings", "mlops")
    assert not answer.understood and answer.text.count('"') >= 4 and "rephrase" in answer.text


@pytest.mark.parametrize("question", ["place an order for product 1", "Please approve all orders", "can you retrain the models",
                                      "delete the decision history", "email customer 200"])
def test_requests_to_act_are_refused(ask, question):
    answer = ask.answer(question, "planner")
    assert not answer.understood and "only read" in answer.text


def test_typos_are_corrected_only_when_one_letter_is_off():
    matcher = Matcher({"stock": ("safety stock", "reorder point")})
    assert matcher._correct("safty") == "safety" and matcher._correct("saefty") == "safety"
    assert matcher._correct("safari") == "safari"


def test_generic_words_alone_do_not_match():
    matcher = Matcher({"lead_time": ("lead time",)})
    assert matcher.scores("what time is it")["lead_time"] == 0 and matcher.scores("lead time")["lead_time"] == pytest.approx(1)
