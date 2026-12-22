(set-logic QF_UF)
(declare-fun |let| (Bool) Bool)
(assert (|let| true))
(check-sat)
