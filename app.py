
import pandas as pd
import numpy as np
import streamlit as st
from datetime import datetime

st.set_page_config(page_title="Lalaleads – Data Playground (SAFE FIXED v2)", layout="wide")

st.title("🧩 Lalaleads – Data Playground (SAFE MODE – v2)")
st.caption("CSV uniquement • Mapping HubSpot • **Filtres libres globaux (ET/OU)** • Pivot dynamique • Export CSV")

# ---------- Helpers ----------
POSSIBLE_DELIMS = [",", ";", "\t", "|"]

@st.cache_data(show_spinner=False)
def read_csv_smart(file, encoding="utf-8", delimiter=None):
    file.seek(0)
    try:
        return pd.read_csv(file, encoding=encoding, sep=delimiter)
    except Exception:
        pass
    for d in POSSIBLE_DELIMS:
        file.seek(0)
        try:
            return pd.read_csv(file, encoding=encoding, sep=d)
        except Exception:
            continue
    raise ValueError("Impossible de lire le CSV (essayez un autre encodage/délimiteur).")

def to_num(x):
    if pd.isna(x): 
        return np.nan
    s = str(x).replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except Exception:
        return np.nan

def contains_any(val, keys):
    if pd.isna(val): 
        return False
    s = str(val).lower()
    for k in keys:
        if k in s:
            return True
    return False

# ---------- Upload ----------
st.sidebar.header("⬆️ Import HubSpot (CSV uniquement)")
files = st.sidebar.file_uploader("Glissez-déposez 1+ CSV (exports HubSpot)", type=["csv"], accept_multiple_files=True)
encoding = st.sidebar.selectbox("Encodage", ["utf-8", "latin-1", "cp1252"], index=0)

if not files:
    st.info("Charge un ou plusieurs **CSV** HubSpot pour commencer.")
    st.stop()

dfs = []
for f in files:
    df = read_csv_smart(f, encoding=encoding)
    df["__source_file"] = f.name
    dfs.append(df)

raw = pd.concat(dfs, ignore_index=True)
raw_cols = list(raw.columns)

# ---------- Mapping ----------
HINTS = {
    "date": ["date", "created", "last", "activity", "appel", "email"],
    "client": ["client", "company", "entreprise", "account", "nom de l'entreprise"],
    "campaign": ["campagne", "campaign"],
    "bdr": ["commercial", "owner", "propriétaire", "bdr", "sales"],
    "lifecycle": ["cycle", "phase", "lifecycle", "rdv"],
    "aircall": ["aircall", "call", "appel", "tags"],
    "lemlist": ["lemlist", "email", "status", "statut"],
    "contacts_count": ["prises de contact", "touches", "attempts", "essais", "nombre de prises"],
    "job_title": ["intitulé", "poste", "title", "fonction"],
    "industry": ["secteur", "industrie", "industry"],
}
def guess_column(cols, keys):
    cl = {c.lower(): c for c in cols}
    for k in keys:
        for lc, orig in cl.items():
            if k in lc:
                return orig
    return None

st.sidebar.markdown("---")
st.sidebar.subheader("🧩 Mapping des colonnes")

def autoselect(label, key):
    g = guess_column(raw_cols, HINTS[key])
    idx = (raw_cols.index(g) + 1) if (g is not None and g in raw_cols) else 0
    return st.sidebar.selectbox(label, [None] + raw_cols, index=idx)

col_date      = autoselect("Colonne date d'activité (appels/emails)", "date")
col_campaign  = autoselect("Campagne", "campaign")
col_bdr       = autoselect("Commercial (BDR)", "bdr")
col_lifecycle = autoselect("Phase du cycle de vie", "lifecycle")
col_aircall   = autoselect("Statut / Tags Appel (Aircall)", "aircall")
col_lemlist   = autoselect("Statut Email (lemlist)", "lemlist")
col_contacts  = autoselect("Nombre de prises de contact (tentatives)", "contacts_count")
col_client    = autoselect("Client / Entreprise", "client")
col_job       = autoselect("Intitulé de poste", "job_title")
col_industry  = autoselect("Secteur d'activité", "industry")

work = raw.copy()

# ---------- Dates / Numériques ----------
if col_date:
    work[col_date] = pd.to_datetime(work[col_date], errors="coerce")
if col_contacts:
    work[col_contacts] = work[col_contacts].apply(to_num)

# ---------- Flags booléens ----------
CALL_CONNECTED = ["connected", "décro", "answered", "meeting", "rappel", "callback", "qualifié", "qualifie"]
CALL_PITCHED   = ["pitch", "demo", "présentation", "presentation"]
CALL_REFUSAL   = ["refus", "pas intéress", "not interested", "désint"]
EMAIL_OPENED   = ["opened", "open"]
EMAIL_REPLIED  = ["replied", "répon", "reply", "interested"]
RDV_KEYWORDS   = ["rdv", "meeting", "rendez-vous"]

def make_bool(series, keys):
    if series is None:
        return pd.Series([False]*len(work))
    return series.apply(lambda x: contains_any(x, keys))

work["__is_connected"] = make_bool(work[col_aircall] if col_aircall else None, CALL_CONNECTED)
work["__is_pitch"]     = make_bool(work[col_aircall] if col_aircall else None, CALL_PITCHED)
work["__is_refus"]     = make_bool(work[col_aircall] if col_aircall else None, CALL_REFUSAL)
work["__is_rdv"]       = (make_bool(work[col_lifecycle] if col_lifecycle else None, RDV_KEYWORDS) |
                          make_bool(work[col_aircall]   if col_aircall   else None, RDV_KEYWORDS))
work["__email_opened"] = make_bool(work[col_lemlist] if col_lemlist else None, EMAIL_OPENED)
work["__email_reply"]  = make_bool(work[col_lemlist] if col_lemlist else None, EMAIL_REPLIED)

# ---------- Filtres globaux (LIBRES) ----------
st.sidebar.markdown("---")
st.sidebar.subheader("🧪 Filtres libres (globaux)")
st.sidebar.caption("Appliqués à toutes les métriques et au pivot (type TCD).")

# 1) Période libre
if col_date and work[col_date].dropna().size > 0:
    min_d = pd.to_datetime(work[col_date]).min().date()
    max_d = pd.to_datetime(work[col_date]).max().date()
    d_from, d_to = st.sidebar.date_input("Période", value=(min_d, max_d), min_value=min_d, max_value=max_d)
    if isinstance(d_from, tuple) or isinstance(d_to, tuple):
        d_from, d_to = min_d, max_d
    mask_date = (work[col_date] >= pd.to_datetime(d_from)) & (work[col_date] <= pd.to_datetime(d_to) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1))
else:
    mask_date = pd.Series([True]*len(work))

# 2) Règles libres
logic = st.sidebar.radio("Combiner les règles avec", ["ET (AND)","OU (OR)"], horizontal=True, index=0)
num_rules = st.sidebar.number_input("Nombre de règles", min_value=0, max_value=8, value=2, step=1)

# Colonnes candidates
numeric_cols = [c for c in work.columns if pd.api.types.is_numeric_dtype(work[c])]
if col_contacts and col_contacts not in numeric_cols:
    numeric_cols.append(col_contacts)

bool_cols = ["__is_connected","__is_pitch","__is_refus","__is_rdv","__email_opened","__email_reply"]
cat_cols = [c for c in work.columns if c not in numeric_cols + bool_cols]

rules = []
for i in range(int(num_rules)):
    st.sidebar.write("**Règle {}**".format(i+1))
    rtype = st.sidebar.selectbox("Type de champ {}".format(i+1), ["Numérique","Booléen","Catégoriel"], key="g_type_{}".format(i))
    if rtype == "Numérique":
        if len(numeric_cols)==0:
            st.sidebar.info("Aucune colonne numérique détectée.")
            continue
        col = st.sidebar.selectbox("Colonne num. {}".format(i+1), numeric_cols, key="g_num_col_{}".format(i))
        op  = st.sidebar.selectbox("Opérateur {}".format(i+1), ["<","≤","=","≥",">","≠","entre"], key="g_num_op_{}".format(i))
        if op == "entre":
            v1 = st.sidebar.number_input("Valeur min {}".format(i+1), value=0.0, key="g_num_v1_{}".format(i))
            v2 = st.sidebar.number_input("Valeur max {}".format(i+1), value=3.0, key="g_num_v2_{}".format(i))
            rules.append(("num_between", col, (v1, v2)))
        else:
            v  = st.sidebar.number_input("Valeur {}".format(i+1), value=3.0, key="g_num_v_{}".format(i))
            rules.append(("num", col, (op, v)))
    elif rtype == "Booléen":
        col = st.sidebar.selectbox("Colonne bool. {}".format(i+1), bool_cols, key="g_bool_col_{}".format(i))
        val = st.sidebar.selectbox("Valeur {}".format(i+1), ["vrai","faux"], key="g_bool_val_{}".format(i))
        rules.append(("bool", col, (val == "vrai")))
    else:
        if len(cat_cols)==0:
            st.sidebar.info("Aucune colonne catégorielle détectée.")
            continue
        col = st.sidebar.selectbox("Colonne cat. {}".format(i+1), cat_cols, key="g_cat_col_{}".format(i))
        op  = st.sidebar.selectbox("Opérateur {}".format(i+1), ["est","n'est pas","contient"], key="g_cat_op_{}".format(i))
        if op == "contient":
            txt = st.sidebar.text_input("Texte {}".format(i+1), key="g_cat_txt_{}".format(i))
            rules.append(("cat_contains", col, txt))
        else:
            vals = st.sidebar.multiselect("Valeurs {}".format(i+1), sorted(work[col].dropna().astype(str).unique()), key="g_cat_vals_{}".format(i))
            rules.append(("cat_in" if op == "est" else "cat_notin", col, vals))

# Compose masks
if logic.startswith("ET"):
    mask_free = pd.Series([True]*len(work))
else:
    mask_free = pd.Series([False]*len(work))

for kind, col, param in rules:
    if kind == "num":
        op, v = param
        series = pd.to_numeric(work[col], errors="coerce")
        if op == "<":  cond = series < v
        elif op == "≤": cond = series <= v
        elif op == "=": cond = series == v
        elif op == "≥": cond = series >= v
        elif op == ">": cond = series > v
        elif op == "≠": cond = series != v
        else: cond = pd.Series([True]*len(work))
    elif kind == "num_between":
        v1, v2 = param
        s = pd.to_numeric(work[col], errors="coerce")
        cond = (s >= min(v1, v2)) & (s <= max(v1, v2))
    elif kind == "bool":
        cond = (work[col] == bool(param))
    elif kind == "cat_contains":
        cond = work[col].astype(str).str.contains(str(param), case=False, na=False)
    elif kind == "cat_in":
        cond = work[col].astype(str).isin([str(x) for x in param])
    elif kind == "cat_notin":
        cond = ~work[col].astype(str).isin([str(x) for x in param])
    else:
        cond = pd.Series([True]*len(work))

    if logic.startswith("ET"):
        mask_free = mask_free & cond
    else:
        mask_free = mask_free | cond

# Apply all global masks (date + free rules)
global_mask = mask_date & mask_free
work = work[global_mask].copy()

st.sidebar.success("Filtres appliqués : {} lignes".format(len(work)))

# =======================
# KPIs simples
# =======================
st.header("📊 KPIs (sur données filtrées)")
def rate(a, b): 
    return (a / b * 100) if b and b > 0 else 0.0

total_contacts = int(work.shape[0])
if col_contacts:
    appels_passes  = int(pd.to_numeric(work[col_contacts], errors="coerce").fillna(0).sum())
else:
    appels_passes  = total_contacts

connectes = int(work["__is_connected"].sum())
pitch     = int(work["__is_pitch"].sum())
refus     = int(work["__is_refus"].sum())
rdv       = int(work["__is_rdv"].sum())
opened    = int(work["__email_opened"].sum())
replied   = int(work["__email_reply"].sum())
sent_emails = total_contacts

r1 = st.columns(4)
r1[0].metric("Appels passés", f"{appels_passes}")
r1[1].metric("Taux de connexion", f"{rate(connectes, appels_passes):.1f}%")
r1[2].metric("Taux de pitch", f"{rate(pitch, max(connectes,1)):.1f}%")
r1[3].metric("Taux de conversion RDV", f"{rate(rdv, max(pitch or connectes,1)):.1f}%")

r2 = st.columns(3)
r2[0].metric("Taux de désintérêt", f"{rate(refus, max(connectes,1)):.1f}%")
r2[1].metric("Taux d'ouverture email", f"{rate(opened, sent_emails):.1f}%")
r2[2].metric("Taux de réponse email", f"{rate(replied, max(opened,1)):.1f}%")

st.markdown("### Données filtrées (aperçu)")
st.dataframe(work.head(300), use_container_width=True)

# =======================
# Pivot dynamique
# =======================
st.header("🧮 Pivot dynamique (sur données filtrées)")
label_map = {}
dims_candidates = []
if col_campaign:  dims_candidates.append(col_campaign);  label_map[col_campaign]  = "Campagne"
if col_bdr:       dims_candidates.append(col_bdr);       label_map[col_bdr]       = "BDR"
if col_job:       dims_candidates.append(col_job);       label_map[col_job]       = "Intitulé de poste"
if col_industry:  dims_candidates.append(col_industry);  label_map[col_industry]  = "Secteur"
if col_lifecycle: dims_candidates.append(col_lifecycle); label_map[col_lifecycle] = "Cycle de vie"

metrics_defs = {
    "Contacts": ("count", lambda df: len(df)),
    "Appels passés (sum)": ("sum_contacts", lambda df: df[col_contacts].sum() if col_contacts else len(df)),
    "Connectés (#)": ("connected", lambda df: int(df['__is_connected'].sum())),
    "Pitch (#)": ("pitch", lambda df: int(df['__is_pitch'].sum())),
    "Refus (#)": ("refus", lambda df: int(df['__is_refus'].sum())),
    "RDV (#)": ("rdv", lambda df: int(df['__is_rdv'].sum())),
    "Emails ouverts (#)": ("opened", lambda df: int(df['__email_opened'].sum())),
    "Emails répondus (#)": ("replied", lambda df: int(df['__email_reply'].sum())),
}

dims_labels = [label_map.get(c, c) for c in dims_candidates]
dims_sel = st.multiselect("Dimensions (lignes)", dims_labels, default=dims_labels[:1] if len(dims_labels)>0 else [])
inv_label = {v:k for k,v in label_map.items()}
dims_cols = [inv_label.get(d, d) for d in dims_sel]
metrics_sel = st.multiselect("Mesures", list(metrics_defs.keys()), default=["Contacts","RDV (#)"])

rows = []
if len(dims_cols) == 0:
    row = {}
    for m in metrics_sel:
        _, fn = metrics_defs[m]
        try:
            row[m] = int(fn(work))
        except Exception:
            row[m] = float(fn(work))
    rows.append(row)
else:
    gb = work.groupby(dims_cols, dropna=False)
    for key, df_chunk in gb:
        key_vals = list(key) if isinstance(key, tuple) else [key]
        row = {}
        for dim_col, val in zip(dims_cols, key_vals):
            row[label_map.get(dim_col, dim_col)] = val
        for m in metrics_sel:
            _, fn = metrics_defs[m]
            try:
                row[m] = int(fn(df_chunk))
            except Exception:
                row[m] = float(fn(df_chunk))
        rows.append(row)

res = pd.DataFrame(rows)
ordered_cols = [label_map.get(c, c) for c in dims_cols] + metrics_sel if len(dims_cols)>0 else metrics_sel
res = res[ordered_cols] if len(res) > 0 and all(c in res.columns for c in ordered_cols) else res

st.dataframe(res, use_container_width=True)
st.download_button("⬇️ Télécharger le pivot (CSV)", data=res.to_csv(index=False).encode("utf-8"),
                   file_name="pivot.csv", mime="text/csv")
