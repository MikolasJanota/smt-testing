(set-logic QF_LRA)
(declare-const x Real)(push 1)(assert (< 0 x 1))(check-sat)(push 1)(assert (= x 2))(check-sat)(pop 2)(assert (= x 2))(check-sat)
