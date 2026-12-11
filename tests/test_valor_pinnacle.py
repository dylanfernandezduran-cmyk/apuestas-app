"""El valor tiene que existir contra Pinnacle sola y a un precio de una casa real (récord al 11-dic: valor sólo-Pinnacle 18-10 +9.6u;
valor sólo por el modelo 51-42 -0.3u; el consenso de Action Network como «casa» 3-7)."""
from server import quality as Q, model as M


def _cand(**k):
    c = dict(market="Spread", side="home", label="X +1.5", price=-150, ev=3.0, ev_pin=3.0, book_real=True, status="PICK", p_final=0.64, p_nv=0.62)
    c.update(k); return c


def test_valor_solo_por_el_modelo_no_se_publica():
    r = Q.publish_reason(_cand(ev_pin=0.4), None, "Alta", "PICK")
    assert r and "sólo del modelo" in r


def test_consenso_no_es_casa():
    r = Q.publish_reason(_cand(book_real=False), None, "Alta", "PICK")
    assert r and "consenso" in r


def test_reprice_calcula_ev_contra_pinnacle_y_casa_real():
    mk = dict(books=[dict(name="Pinnacle", kind="sharp", ml=dict(home=-110, away=100)),
                     dict(name="Caliente", kind="book", ml=dict(home=110, away=-130))],
              sharp_nv=dict(ml=dict(home=0.5, away=0.5)))
    c = dict(market="ML", side="home", label="Casa", price=-110, p_model=0.56, p_model_raw=0.56, p_nv=0.5, line=None)
    M.reprice([c], mk)
    assert c["book"] == "Caliente" and c["book_real"] is True
    assert abs(c["ev_pin"] - 5.0) < 0.01
    c2 = dict(market="ML", side="home", label="Casa", price=-110, p_model=0.56, p_model_raw=0.56, p_nv=0.5, line=None)
    M.reprice([c2], dict(books=[dict(name="Consenso AN", kind="consensus", ml=dict(home=120))], sharp_nv=dict(ml=dict(home=0.5, away=0.5))))
    assert c2["book_real"] is False
