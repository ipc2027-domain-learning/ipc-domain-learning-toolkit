(define (domain ferry)
  (:requirements :strips :typing)
  (:types place car)
  (:constants a b c d e - place
              car1 car2 car3 car4 car5 - car)
  (:predicates (not-eq ?x - place ?y - place) (at-ferry ?l - place)
               (at ?c - car ?l - place) (empty-ferry) (on ?c - car))
  (:action sail
    :parameters (?from - place ?to - place)
    :precondition (and (at-ferry ?from) (not-eq ?from ?to))
    :effect (and (at-ferry ?to) (not (at-ferry ?from))))
  (:action board
    :parameters (?c - car ?l - place)
    :precondition (and (at ?c ?l) (at-ferry ?l) (empty-ferry))
    :effect (and (on ?c) (not (at ?c ?l)) (not (empty-ferry))))
  (:action debark
    :parameters (?c - car ?l - place)
    :precondition (and (on ?c) (at-ferry ?l))
    :effect (and (at ?c ?l) (empty-ferry) (not (on ?c)))))
