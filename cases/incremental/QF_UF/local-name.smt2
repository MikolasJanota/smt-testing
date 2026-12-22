(set-logic QF_UF)
(push 1)(declare-const |x| Bool)(assert x)(check-sat)(pop 1)(declare-const x Bool)(assert (not |x|))(check-sat)
