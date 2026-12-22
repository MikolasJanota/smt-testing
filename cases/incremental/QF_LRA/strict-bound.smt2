(set-logic QF_LRA)
(declare-const x Real)(assert (<= x 1))(push 1)(assert (> x 1))(check-sat)(pop 1)(assert (= x 1))(check-sat)
