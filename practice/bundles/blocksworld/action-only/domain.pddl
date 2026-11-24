(define (domain blocksworld)
    (:requirements :strips :typing)
    (:types
        block - object
    )
    (:constants b1 b2 b3 b4 b5 b6 - block)
    (:action pickup
        :parameters (?x - block)
    )
     (:action putdown
        :parameters (?x - block)
    )
     (:action stack
        :parameters (?x - block ?y - block)
    )
     (:action unstack
        :parameters (?x - block ?y - block)
    )
)
