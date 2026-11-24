(define (domain gripper)
    (:requirements :strips :typing)
    (:types
        ball gripper room - object
    )
    (:constants ball1 ball2 ball3 ball4 - ball left right - gripper rooma roomb - room)
    (:action drop
        :parameters (?b - ball ?r - room ?g - gripper)
    )
     (:action move
        :parameters (?from - room ?to - room)
    )
     (:action pick
        :parameters (?b - ball ?r - room ?g - gripper)
    )
)
