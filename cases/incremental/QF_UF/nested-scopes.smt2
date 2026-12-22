(set-logic QF_UF)
(declare-const p Bool)(assert p)(check-sat)(push 1)(assert (not p))(check-sat)(push 1)(check-sat)(pop 2)(check-sat)
