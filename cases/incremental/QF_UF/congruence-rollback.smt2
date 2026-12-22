(set-logic QF_UF)
(declare-sort U 0)(declare-const x U)(declare-const y U)(declare-fun f (U) U)(assert (distinct (f x) (f y)))(push 1)(assert (= x y))(check-sat)(pop 1)(check-sat)
