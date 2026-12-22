(set-logic QF_UF)
(declare-const |let| Bool)
(assert (let ((x |let|)) (not x)))
(check-sat)
