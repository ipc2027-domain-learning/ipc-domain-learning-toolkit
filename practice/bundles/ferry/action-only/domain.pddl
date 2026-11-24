(define (domain ferry)
    (:requirements :strips :typing)
    (:types
        car place - object
    )
    (:constants car1 car2 car3 car4 car5 - car a b c d e - place)
    (:action board
        :parameters (?c - car ?l - place)
    )
     (:action debark
        :parameters (?c - car ?l - place)
    )
     (:action sail
        :parameters (?from - place ?to - place)
    )
)
