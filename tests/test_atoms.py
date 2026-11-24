from pddl import parse_domain

from ipc_dlt import atom_set

SHELL = """
(define (domain Toy)
  (:requirements :strips :typing)
  (:types vehicle place - object truck - vehicle)
  (:constants T1 - truck v1 - vehicle L1 L2 - place)
  (:predicates (at ?v - vehicle ?p - place) (handempty) (link ?a ?b - place))
  (:action noop :parameters (?t - truck))
)
"""


def _shell(tmp_path, text=SHELL):
    path = tmp_path / "domain.pddl"
    path.write_text(text)
    return parse_domain(str(path))


def test_atom_set_is_every_type_consistent_ground_atom_sorted(tmp_path):
    assert atom_set(_shell(tmp_path)) == [
        "(at T1 L1)",
        "(at T1 L2)",
        "(at v1 L1)",
        "(at v1 L2)",
        "(handempty)",
        "(link L1 L1)",
        "(link L1 L2)",
        "(link L2 L1)",
        "(link L2 L2)",
    ]


def test_atom_set_is_empty_without_predicates(tmp_path):
    text = """
    (define (domain Toy)
      (:requirements :strips :typing)
      (:types place)
      (:constants L1 - place)
      (:action noop :parameters (?p - place))
    )
    """
    assert atom_set(_shell(tmp_path, text)) == []
