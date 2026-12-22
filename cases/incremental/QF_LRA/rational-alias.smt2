(set-logic QF_LRA)
(declare-const x Real)(assert (= x 0.125))(check-sat)(push 1)(assert (distinct x (/ 1 8)))(check-sat)(pop 1)(check-sat)
