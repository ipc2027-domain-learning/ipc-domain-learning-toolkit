(define (domain lamps)
  (:requirements :strips :typing)
  (:types lamp socket)
  (:constants l1 l2 l3 l4 - lamp s1 s2 s3 - socket)
  (:predicates (fits ?l - lamp ?s - socket) (plugged ?l - lamp ?s - socket)
               (free ?s - socket) (lit ?l - lamp) (dark ?l - lamp))
  (:action plug-in
    :parameters (?l - lamp ?s - socket)
    :precondition (and (fits ?l ?s) (free ?s))
    :effect (and (plugged ?l ?s) (not (free ?s))))
  (:action unplug
    :parameters (?l - lamp ?s - socket)
    :precondition (and (plugged ?l ?s) (dark ?l))
    :effect (and (not (plugged ?l ?s)) (free ?s)))
  (:action switch-on
    :parameters (?l - lamp ?s - socket)
    :precondition (and (plugged ?l ?s) (dark ?l))
    :effect (and (lit ?l) (not (dark ?l))))
  (:action switch-off
    :parameters (?l - lamp ?s - socket)
    :precondition (and (plugged ?l ?s) (lit ?l))
    :effect (and (not (lit ?l)) (dark ?l))))
