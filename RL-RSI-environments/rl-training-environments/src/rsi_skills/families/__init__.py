"""Generators of training tasks. Each module has CARD, which describes the skill, and `make(seed, level)`, which gives the sections of
a draft as in rsigym-rsibench/drafts/: task, truth, setup, initial_test, final_test, solution, careless; and, if the user has more to say
after the first turn, later_requests. The same arguments give the same bytes."""
import re
from importlib import import_module

FAMILIES = {"trainer-policy": "trainer_policy", "trainer-audit": "trainer_audit", "trainer-queue": "trainer_queue",
            "web-stock": "web_stock", "web-claims": "web_claims", "web-inbox": "web_inbox", "web-rooms": "web_rooms", "web-accounts": "web_accounts"}
LEVELS = (1, 2, 3)


def family(skill):
    return import_module(f".{FAMILIES[skill]}", __package__)


def name_of(skill, level, seed):
    return f"{skill}-l{level}-{seed:06}"


def parse(name):
    """(skill, level, seed) of an instance's name, or None if it isn't one"""
    m = re.fullmatch(r"(.+)-l(\d)-(\d{6})", name)
    return (m[1], int(m[2]), int(m[3])) if m and m[1] in FAMILIES else None
