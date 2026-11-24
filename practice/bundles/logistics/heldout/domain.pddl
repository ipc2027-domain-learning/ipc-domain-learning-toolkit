(define (domain logistics)
  (:requirements :strips :typing)
  (:types truck airplane package location city)
  (:constants c1 c2 - city
              l1 l2 l3 l4 - location
              t1 t2 - truck
              plane1 - airplane
              p1 p2 p3 - package)
  (:predicates (at-truck ?t - truck ?l - location) (at-plane ?a - airplane ?l - location)
               (at ?p - package ?l - location) (in-truck ?p - package ?t - truck)
               (in-plane ?p - package ?a - airplane) (in-city ?l - location ?c - city)
               (airport ?l - location))
  (:action load-truck
    :parameters (?p - package ?t - truck ?l - location)
    :precondition (and (at ?p ?l) (at-truck ?t ?l))
    :effect (and (in-truck ?p ?t) (not (at ?p ?l))))
  (:action unload-truck
    :parameters (?p - package ?t - truck ?l - location)
    :precondition (and (in-truck ?p ?t) (at-truck ?t ?l))
    :effect (and (at ?p ?l) (not (in-truck ?p ?t))))
  (:action load-plane
    :parameters (?p - package ?a - airplane ?l - location)
    :precondition (and (at ?p ?l) (at-plane ?a ?l))
    :effect (and (in-plane ?p ?a) (not (at ?p ?l))))
  (:action unload-plane
    :parameters (?p - package ?a - airplane ?l - location)
    :precondition (and (in-plane ?p ?a) (at-plane ?a ?l))
    :effect (and (at ?p ?l) (not (in-plane ?p ?a))))
  (:action drive
    :parameters (?t - truck ?from - location ?to - location ?c - city)
    :precondition (and (at-truck ?t ?from) (in-city ?from ?c) (in-city ?to ?c))
    :effect (and (at-truck ?t ?to) (not (at-truck ?t ?from))))
  (:action fly
    :parameters (?a - airplane ?from - location ?to - location)
    :precondition (and (at-plane ?a ?from) (airport ?from) (airport ?to))
    :effect (and (at-plane ?a ?to) (not (at-plane ?a ?from)))))
