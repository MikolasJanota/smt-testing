(set-logic QF_UF)
(declare-sort U 0)(declare-const x U)(declare-fun f (U) U)(assert (= x (f x x)))
