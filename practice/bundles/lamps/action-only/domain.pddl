(define (domain lamps)
    (:requirements :strips :typing)
    (:types
        lamp socket - object
    )
    (:constants l1 l2 l3 l4 - lamp s1 s2 s3 - socket)
    (:action plug-in
        :parameters (?l - lamp ?s - socket)
    )
     (:action switch-off
        :parameters (?l - lamp ?s - socket)
    )
     (:action switch-on
        :parameters (?l - lamp ?s - socket)
    )
     (:action unplug
        :parameters (?l - lamp ?s - socket)
    )
)
