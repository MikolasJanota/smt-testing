(set-logic QF_UF)
(declare-const p Bool)(assert p)(check-sat-assuming ((not p)))(check-sat)(check-sat-assuming (p))
