(define (domain logistics)
    (:requirements :strips :typing)
    (:types
        airplane city location package truck - object
    )
    (:constants plane1 - airplane c1 c2 - city l1 l2 l3 l4 - location p1 p2 p3 - package t1 t2 - truck)
    (:predicates (airport ?l - location)  (at ?p - package ?l - location)  (at-plane ?a - airplane ?l - location)  (at-truck ?t - truck ?l - location)  (in-city ?l - location ?c - city)  (in-plane ?p - package ?a - airplane)  (in-truck ?p - package ?t - truck))
    (:action drive
        :parameters (?t - truck ?from - location ?to - location ?c - city)
    )
     (:action fly
        :parameters (?a - airplane ?from - location ?to - location)
    )
     (:action load-plane
        :parameters (?p - package ?a - airplane ?l - location)
    )
     (:action load-truck
        :parameters (?p - package ?t - truck ?l - location)
    )
     (:action unload-plane
        :parameters (?p - package ?a - airplane ?l - location)
    )
     (:action unload-truck
        :parameters (?p - package ?t - truck ?l - location)
    )
)
