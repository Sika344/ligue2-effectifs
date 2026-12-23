#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_cotedivoire.py — recense les joueurs IVOIRIENS présents dans les données
StatsBomb et produit un classeur Excel EXHAUSTIF.

Même famille que build_benin.py et build_mauritanie.py, avec une différence de
fond : ces deux-là retenaient 43 colonnes choisies à la main. Celui-ci prend
TOUT ce que la licence expose, et classe chaque métrique selon qu'elle décrit
le joueur avec ou sans le ballon.

Sans rapport avec le site : ce script ne lit ni n'écrit aucun fichier du
dépôt. Il produit joueurs_cotedivoire.xlsx, récupéré comme artefact du run.

=========================================== POURQUOI ON NE FIGE PAS LA LISTE
Je ne peux pas savoir à l'avance ce que `player_season_stats` renvoie sur
cette licence : le catalogue bouge d'une version d'API à l'autre, et toutes
les compétitions n'exposent pas les mêmes champs. Écrire une liste en dur
serait donc soit incomplet, soit plein de colonnes mortes.

Le script DÉCOUVRE les colonnes à l'exécution, les classe par phase de jeu,
et imprime en fin de run :
  - le nombre de colonnes vues,
  - celles qu'il n'a pas su classer, nommément.

Cette dernière liste est la pièce importante : une métrique inconnue n'est
pas perdue, elle atterrit dans le groupe « À classer » et apparaît dans le
journal, pour qu'on la range correctement au prochain passage.

================================================================= LA MÉTHODE
StatsBomb ne donne pas « Côte d'Ivoire » en clair : chaque ligne porte un
`country_id` numérique. On identifie ce code en cherchant des internationaux
ivoiriens connus, puis on retient le code porté par le plus de témoins
DISTINCTS. Si l'étape échoue, le script s'arrête sans rien écrire : un
classeur vide serait ambigu.

Les témoins sont choisis pour leur nom DISTINCTIF. Beaucoup d'Ivoiriens
portent des noms très répandus en Afrique de l'Ouest — Fofana, Koné, Diallo,
Touré, Ouattara, Kamara — et un homonyme malien ou guinéen voterait pour le
mauvais pays. Ces noms-là sont écartés des témoins, mais restent évidemment
récoltés dans le classeur.

============================================================== LA COUVERTURE
La licence couvre une soixantaine de compétitions, essentiellement
européennes. Contrairement au Bénin et à la Mauritanie, la quasi-totalité
des internationaux ivoiriens y évolue : le fichier devrait être nettement
plus complet. Les joueurs du championnat ivoirien, eux, n'y seront pas.

USAGE :
    SB_USERNAME='…' SB_PASSWORD='…' SAISONS=3 python build_cotedivoire.py
    SB_USERNAME='…' SB_PASSWORD='…' CODE_PAYS=55 python build_cotedivoire.py
"""

import os
import re
import sys
import math
import datetime
import collections

from statsbombpy import sb

SORTIE = "joueurs_cotedivoire.xlsx"
NB_SAISONS = int(os.environ.get("SAISONS", "3"))
TEMOINS_MINIMUM = int(os.environ.get("TEMOINS_MINIMUM", "3"))
CODE_FORCE = os.environ.get("CODE_PAYS", "").strip()

# Demandé explicitement : on garde TOUTES les colonnes, même entièrement
# vides. Mettre GARDER_VIDES=0 les écarterait.
GARDER_VIDES = os.environ.get("GARDER_VIDES", "1") != "0"


# ---------------------------------------------------------------- TÉMOINS
# Internationaux ivoiriens au nom distinctif, évoluant dans des championnats
# couverts par la licence. Écrits sans accent : la comparaison est normalisée.
#
# ÉCARTÉS VOLONTAIREMENT, malgré leur sélection : Mohamed Koné, Kassoum
# Ouattara, Abdoul Ouattara, Abdoulaye Kanté, Yaya Fofana, Rayan Fofana,
# Hassane Kamara. Trop d'homonymes possibles dans les mêmes compétitions.
TEMOINS = [
    "Sebastien Haller", "Franck Kessie", "Nicolas Pepe", "Evan Ndicka",
    "Ibrahim Sangare", "Ousmane Diomande", "Odilon Kossounou", "Wilfried Singo",
    "Simon Adingra", "Amad Diallo", "Seko Fofana", "Christian Kouame",
    "Jonathan Bamba", "Maxwel Cornet", "Serge Aurier", "Jean-Philippe Krasso",
    "Karim Konate", "Oumar Diakite", "Yan Diomande", "Elye Wahi",
    "Emmanuel Agbadou", "Oumar Solet", "Malick Yalcouye", "Christ Inao Oulai",
    "Bazoumana Toure", "Martial Godo", "Yahia Fofana", "Alban Lafont",
    "Guela Doue", "Yann Gboho", "Luck Zogbe", "Ghislain Konan",
]

# ------------------------------------------------------------- SÉLECTION
# Liste d'Hervé Renard de novembre 2026, éliminatoires de la CAN 2027,
# double confrontation contre la Gambie (12 et 17 novembre).
# Le club est celui annoncé à l'époque ; les sources divergent sur quelques
# cas, et un joueur a pu changer depuis. Il n'entre pas dans le calcul : la
# correspondance se fait sur le nom.
SELECTION = [
    ("Yahia Fofana", "Gardien", "Rizespor", "Turquie"),
    ("Alban Lafont", "Gardien", "Amedspor", "Turquie"),
    ("Mohamed Koné", "Gardien", "Charleroi", "Belgique"),

    ("Emmanuel Agbadou", "Défenseur", "Beşiktaş", "Turquie"),
    ("Kassoum Ouattara", "Défenseur", "Beşiktaş", "Turquie"),
    ("Evan Ndicka", "Défenseur", "AS Roma", "Italie"),
    ("Ousmane Diomandé", "Défenseur", "Nottingham Forest", "Angleterre"),
    ("Oumar Solet", "Défenseur", "Udinese", "Italie"),
    ("Hassane Kamara", "Défenseur", "Udinese", "Italie"),
    ("Luck Zogbé", "Défenseur", "Brest", "France"),
    ("Abdoul Ouattara", "Défenseur", "Ipswich", "Angleterre"),

    ("Franck Kessié", "Milieu", "Atalanta", "Italie"),
    ("Ibrahim Sangaré", "Milieu", "Nottingham Forest", "Angleterre"),
    ("Christ Inao Oulaï", "Milieu", "Fiorentina", "Italie"),
    ("Malick Yalcouyé", "Milieu", "Brighton", "Angleterre"),
    ("Patrick Zabi", "Milieu", "Paris FC", "France"),
    ("Abdoulaye Kanté", "Milieu", "Al-Ettifaq", "Arabie saoudite"),
    ("Yaya Kader Fofana", "Milieu", "Reims", "France"),

    ("Amad Diallo", "Attaquant", "—", "—"),
    ("Nicolas Pépé", "Attaquant", "Villarreal", "Espagne"),
    ("Bazoumana Touré", "Attaquant", "Newcastle", "Angleterre"),
    ("Elye Wahi", "Attaquant", "Nice", "France"),
    ("Yoann Bonny", "Attaquant", "Inter", "Italie"),
    ("Martial Godo", "Attaquant", "—", "—"),
    ("Yan Diomandé", "Attaquant", "Real Madrid", "Espagne"),

    # Hors liste de novembre (blessure, ou liste de septembre), mais
    # internationaux ivoiriens : on vérifie quand même s'ils sont dans les
    # données.
    ("Ghislain Konan", "Défenseur", "—", "—"),
    ("Sébastien Haller", "Attaquant", "—", "—"),
    ("Simon Adingra", "Attaquant", "—", "—"),
    ("Wilfried Singo", "Défenseur", "—", "—"),
    ("Odilon Kossounou", "Défenseur", "—", "—"),
    ("Seko Fofana", "Milieu", "—", "—"),
    ("Christian Kouamé", "Attaquant", "—", "—"),
    ("Guéla Doué", "Défenseur", "—", "—"),
    ("Yann Gboho", "Milieu", "—", "—"),
]


# ------------------------------------------------------ LE CLASSEMENT
# L'ORDRE COMPTE : la première règle qui correspond gagne. Les motifs les
# plus spécifiques doivent donc venir avant les plus généraux. Exemple
# concret : `obv_defensive_action` doit tomber dans « Sans ballon » AVANT que
# le motif générique `obv` ne l'attire dans « Avec ballon ».
#
# Chaque règle est (motif, groupe). Le motif est cherché n'importe où dans le
# nom de colonne, une fois retiré le préfixe « player_season_ ».
REGLES = [
    # --- Identité et volume de jeu
    (r"^(minutes|appearances|starting_appearances|90s|match)", "Identité"),
    (r"^(age|birth|height|weight|nationality|country|team|player|competition|season)", "Identité"),
    (r"^(primary_)?position$", "Identité"),   # ancré : « positioning_error » est une métrique de GARDIEN

    # --- Gardien : d'abord, parce que plusieurs de ses métriques contiennent
    #     « pass », « shot » ou « save » et seraient happées ailleurs.
    (r"(^gk_|_gk_|goalkeeper|keeper)", "Gardien"),
    (r"(save|shot_stopping|gsaa|goals_conceded|xs_|claim|punch|smother|sweeper|clcaa|positioning_error)", "Gardien"),

    # --- Discipline
    (r"(yellow|red_card|card|foul)", "Discipline"),

    # --- Duels : ni tout à fait avec, ni tout à fait sans le ballon.
    (r"(aerial|duel|challenge)", "Duels"),

    # --- Sans ballon : AVANT les motifs génériques « pass », « obv », etc.
    # Le joueur PRESSÉ a le ballon : ses passes sous pression décrivent sa
    # technique sous contrainte, pas son travail défensif. À distinguer de
    # « pressures_90 », qui est la pression qu\'il EXERCE.
    (r"^(un)?pressured_", "Avec ballon"),
    (r"(pressure|pressing|counterpress|press_)", "Sans ballon"),
    (r"(tackle|interception|block|clearance|recovery|recoveries|regain)", "Sans ballon"),
    (r"(defensive|def_action|aggressive_action|padj|ball_recoveries)", "Sans ballon"),
    (r"(obv_defensive)", "Sans ballon"),
    (r"(fhalf_(pressure|counterpress|ball_recover)|average_(x_)?defensive)", "Sans ballon"),

    # --- Avec ballon
    (r"(xg|np_xg|shot|goal|conversion|finishing)", "Avec ballon"),
    (r"(assist|xa|key_pass|through_ball|cross|box)", "Avec ballon"),
    (r"(pass|carr(y|ies)|dribble|touch|possession|progression|obv|xgchain|xgbuildup)", "Avec ballon"),
    (r"(turnover|dispossess|miscontrol|offside|received|receipt)", "Avec ballon"),
    (r"(long_ball|forward|sideways|backward|deep_|final_third|penalty_area)", "Avec ballon"),
]

# Libellés français des métriques les plus courantes. Les autres reçoivent un
# libellé fabriqué depuis la clé — lisible, mais pas élégant. La clé exacte
# reste toujours consultable dans l'onglet « Dictionnaire ».
LIBELLES = {
    "minutes": "Minutes",
    "appearances": "Matchs",
    "starting_appearances": "Titularisations",
    "90s_played": "Matchs de 90 min",
    "goals_90": "Buts /90",
    "assists_90": "Passes D /90",
    "np_goals_90": "Buts hors pen /90",
    "np_xg_90": "xG hors pen /90",
    "np_xg_per_shot": "xG par tir",
    "shots_90": "Tirs /90",
    "conversion_ratio": "Conversion %",
    "touches_inside_box_90": "Touches surface /90",
    "xa_90": "xA /90",
    "key_passes_90": "Passes clés /90",
    "op_passes_into_box_90": "Passes surface /90",
    "op_xgchain_90": "xGChain /90",
    "op_xgbuildup_90": "xGBuildup /90",
    "obv_90": "OBV /90",
    "obv_pass_90": "OBV passe /90",
    "obv_shot_90": "OBV tir /90",
    "obv_dribble_carry_90": "OBV conduite /90",
    "obv_defensive_action_90": "OBV action déf. /90",
    "deep_progressions_90": "Progressions /90",
    "carries_90": "Conduites /90",
    "dribbles_90": "Dribbles /90",
    "dribble_ratio": "Dribbles réussis %",
    "passing_ratio": "Passes réussies %",
    "op_passes_90": "Passes jeu courant /90",
    "forward_pass_proportion": "Part de passes avant",
    "long_balls_90": "Longs ballons /90",
    "long_ball_ratio": "Longs ballons réussis %",
    "crosses_90": "Centres /90",
    "crossing_ratio": "Centres réussis %",
    "dispossessions_90": "Pertes au contrôle /90",
    "turnovers_90": "Pertes de balle /90",
    "tackles_and_interceptions_90": "Tacles + inter. /90",
    "padj_tackles_90": "Tacles ajustés /90",
    "padj_interceptions_90": "Interceptions ajustées /90",
    "padj_pressures_90": "Pressions ajustées /90",
    "pressures_90": "Pressions /90",
    "counterpressures_90": "Contre-pressions /90",
    "pressure_regains_90": "Récup. après pression /90",
    "counterpressure_regains_90": "Récup. après contre-pression /90",
    "ball_recoveries_90": "Récupérations /90",
    "clearances_90": "Dégagements /90",
    "blocks_per_shot": "Tirs bloqués par tir",
    "aggressive_actions_90": "Actions agressives /90",
    "defensive_action_regains_90": "Regains sur action déf. /90",
    "average_x_defensive_action": "Hauteur moy. action déf.",
    "aerial_ratio": "Duels aériens %",
    "aerial_wins_90": "Duels aériens gagnés /90",
    "challenge_ratio": "Duels 1v1 gagnés %",
    "yellow_cards_90": "Jaunes /90",
    "red_cards_90": "Rouges /90",
    "fouls_90": "Fautes /90",
    "fouls_won_90": "Fautes obtenues /90",
    "pressured_passing_ratio": "Passes sous pression %",
    "unpressured_passing_ratio": "Passes sans pression %",
    "pressured_long_balls_90": "Longs ballons sous pression /90",
    "gsaa_90": "Buts évités /90",
    "save_ratio": "Arrêts %",
    "xs_ratio": "xSave %",
    "goals_conceded_90": "Buts encaissés /90",
    "gk_shot_stopping_90": "Arrêts (valeur) /90",
    "positive_outcome_90": "Issues favorables /90",
}

# Ordre d'affichage des groupes dans le classeur, et leur couleur d'en-tête.
GROUPES = [
    ("Identité",    "FFE8EAF0"),
    ("Avec ballon", "FFE6F1FB"),
    ("Sans ballon", "FFFAECE7"),
    ("Duels",       "FFEAF3DE"),
    ("Discipline",  "FFF1EFE8"),
    ("Gardien",     "FFFAEEDA"),
    ("À classer",   "FFFFF3F3"),
]
ORDRE = {g: i for i, (g, _c) in enumerate(GROUPES)}
COULEURS = dict(GROUPES)

PREFIXE = "player_season_"


def nn(s):
    import unicodedata
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def base_de(col):
    """Nom de colonne sans le préfixe StatsBomb."""
    c = str(col)
    return c[len(PREFIXE):] if c.startswith(PREFIXE) else c


def groupe_de(col):
    b = base_de(col)
    for motif, groupe in REGLES:
        if re.search(motif, b):
            return groupe
    return "À classer"


def libelle_de(col):
    b = base_de(col)
    if b in LIBELLES:
        return LIBELLES[b]
    # Libellé fabriqué : lisible sans être joli. Mieux vaut « Op passes into
    # box 90 » qu'une clé brute en minuscules avec des soulignés.
    t = b.replace("_", " ").strip()
    t = re.sub(r"\b90\b", "/90", t)
    t = re.sub(r"\bratio\b", "%", t)
    t = re.sub(r"\bpct\b", "%", t)
    return t[:1].upper() + t[1:]


def decimales_de(col):
    """Nombre de décimales à afficher, déduit du nom quand on ne sait pas.
    Un ratio se lit à trois décimales, une cadence à deux, un comptage à
    zéro. Se tromper ici n'altère aucune donnée : seul l'affichage change."""
    b = base_de(col)
    if re.search(r"(ratio|proportion|pct|percent|_per_)", b):
        return 3
    if re.search(r"(minutes|appearances|_count|^matches)", b):
        return 0
    if b.endswith("_90") or re.search(r"(xg|xa|obv)", b):
        return 2
    return 2


def val(row, cle):
    if cle not in row:
        return None
    v = row[cle]
    # NaN n'est pas None, et NaN == NaN est faux : c'est le seul test fiable.
    if v is None or v != v:
        return None
    return v


def age_de(dob):
    try:
        n = datetime.date.fromisoformat(str(dob)[:10])
    except Exception:
        return None
    a = datetime.date.today()
    return a.year - n.year - ((a.month, a.day) < (n.month, n.day))


# Colonnes d'identité construites par le script, pas lues telles quelles.
IDENTITE = ["Joueur", "Équipe", "Compétition", "Pays", "Saison", "Poste", "Âge"]


def main():
    if not (os.environ.get("SB_USERNAME") and os.environ.get("SB_PASSWORD")):
        raise SystemExit("ERREUR : SB_USERNAME / SB_PASSWORD manquants.")

    comps = sb.competitions()
    print("Licence : %d combinaisons compétition-saison" % len(comps))

    cibles = []
    for cid, grp in comps.groupby("competition_id"):
        g = grp.sort_values("season_id", ascending=False).head(NB_SAISONS)
        for _, r in g.iterrows():
            cibles.append((int(cid), int(r["season_id"]),
                           str(r.get("competition_name") or ""),
                           str(r.get("country_name") or ""),
                           str(r.get("season_name") or "")))
    print("%d compétitions-saisons à balayer (%d dernières saisons)"
          % (len(cibles), NB_SAISONS))

    temoins = {nn(t) for t in TEMOINS}
    vus = collections.defaultdict(set)
    colonnes = set()          # toutes les colonnes player_season_* rencontrées
    cache = {}
    echecs = 0

    for i, (cid, sid, cnom, pays, snom) in enumerate(cibles, 1):
        try:
            df = sb.player_season_stats(competition_id=cid, season_id=sid)
        except Exception:
            echecs += 1
            continue
        if df is None or not len(df):
            continue
        cache[(cid, sid)] = (df, cnom, pays, snom)
        colonnes.update(c for c in df.columns if str(c).startswith(PREFIXE))
        for _, r in df.iterrows():
            n = nn(r.get("player_name"))
            if n in temoins:
                c = r.get("country_id")
                if c is not None and c == c:
                    vus[int(c)].add(n)
        if i % 25 == 0:
            print("   %d/%d balayées…" % (i, len(cibles)))

    # --- le vote, imprimé en entier
    print("\nRépartition des témoins par code pays :")
    for c, noms_c in sorted(vus.items(), key=lambda kv: -len(kv[1])):
        print("   code %-6s %2d témoin(s) : %s"
              % (c, len(noms_c), ", ".join(sorted(noms_c))))
    manquants = temoins - set().union(*vus.values()) if vus else temoins
    if manquants:
        print("   %d témoin(s) introuvable(s) : %s"
              % (len(manquants), ", ".join(sorted(manquants))))

    if CODE_FORCE:
        code = int(CODE_FORCE)
        print("\nCode pays FORCÉ à la main : %s (CODE_PAYS)" % code)
    else:
        if not vus:
            raise SystemExit(
                "\nÉCHEC : aucun international ivoirien retrouvé parmi les "
                "témoins. Impossible d'identifier le code pays — rien n'a été "
                "écrit.")
        classement = sorted(vus.items(), key=lambda kv: -len(kv[1]))
        code, noms_c = classement[0]
        if len(noms_c) < TEMOINS_MINIMUM:
            raise SystemExit(
                "\nÉCHEC : le code le mieux placé (%s) n'est porté que par %d "
                "témoin(s), il en faut %d. Rien n'a été écrit. Relance avec "
                "CODE_PAYS=<code> si tu sais lequel est le bon."
                % (code, len(noms_c), TEMOINS_MINIMUM))
        print("\nCode pays retenu : %s (%d témoins distincts)" % (code, len(noms_c)))
        if len(classement) > 1:
            c2, n2 = classement[1]
            if len(n2) >= len(noms_c) - 1:
                print("   !! ATTENTION : le code %s est porté par %d témoin(s), "
                      "presque autant. Vote serré — vérifie avant d'exploiter."
                      % (c2, len(n2)))

    # --- les colonnes, découvertes puis classées
    colonnes = sorted(colonnes)
    print("\n%d colonnes player_season_* découvertes." % len(colonnes))
    par_groupe = collections.defaultdict(list)
    for c in colonnes:
        par_groupe[groupe_de(c)].append(c)
    for g, _c in GROUPES:
        if par_groupe.get(g):
            print("   %-12s %3d colonne(s)" % (g, len(par_groupe[g])))
    inclassees = par_groupe.get("À classer") or []
    if inclassees:
        print("\n   %d colonne(s) non classée(s) — à ranger au prochain passage :"
              % len(inclassees))
        for c in inclassees:
            print("      %s" % c)

    # Ordre final : groupe, puis alphabétique dans le groupe. L'identité
    # construite par le script vient toujours en tête.
    mesures = sorted(colonnes, key=lambda c: (ORDRE[groupe_de(c)], base_de(c)))

    # --- la récolte
    lignes = []
    for (cid, sid), (df, cnom, pays, snom) in cache.items():
        for _, r in df.iterrows():
            c = r.get("country_id")
            if c is None or c != c or int(c) != code:
                continue
            l = {"Compétition": cnom, "Pays": pays, "Saison": snom,
                 "Joueur": r.get("player_name"), "Équipe": r.get("team_name"),
                 "Poste": r.get("primary_position"),
                 "Âge": age_de(r.get("birth_date"))}
            for col in mesures:
                l[col] = val(r, col)
            lignes.append(l)

    lignes.sort(key=lambda x: (nn(x.get("Joueur")), str(x.get("Saison")),
                               str(x.get("Compétition"))))
    noms = {nn(x["Joueur"]) for x in lignes}
    print("\n%d lignes | %d joueurs distincts | %d compétitions illisibles"
          % (len(lignes), len(noms), echecs))

    # Demandé : on garde les colonnes même vides. On DIT quand même lesquelles
    # le sont, sinon on prendrait une colonne vide pour une donnée à zéro.
    vides = [c for c in mesures
             if not any(l.get(c) is not None for l in lignes)]
    if vides:
        print("%d colonne(s) entièrement vide(s), conservées comme demandé :"
              % len(vides))
        for c in vides:
            print("      %s" % c)
        if not GARDER_VIDES:
            mesures = [c for c in mesures if c not in vides]
            print("   (GARDER_VIDES=0 : elles sont finalement écartées)")

    ecrire(lignes, noms, code, vus, mesures, vides, len(colonnes))


def ecrire(lignes, noms, code, vus, mesures, vides, nb_colonnes):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    # La police par défaut est posée une fois sur le style « Normal » plutôt
    # que cellule par cellule. Avec une centaine de colonnes et des centaines
    # de lignes, écrire un objet Font par cellule ferait un fichier plusieurs
    # fois plus lourd, pour un résultat identique à l'écran.
    wb._named_styles["Normal"].font = Font(name="Arial", size=10)

    ws = wb.active
    ws.title = "Joueurs"
    gris = Side(style="thin", color="FFD0D0D0")
    bord = Border(bottom=gris)

    entetes = [("Identité", t, None) for t in IDENTITE] + \
              [(groupe_de(c), libelle_de(c), decimales_de(c)) for c in mesures]
    cles = IDENTITE + list(mesures)

    for j, (groupe, titre, _dec) in enumerate(entetes, 1):
        a = ws.cell(row=1, column=j, value=groupe)
        a.font = Font(name="Arial", size=9, bold=True, color="FF4A4A4A")
        a.fill = PatternFill("solid", fgColor=COULEURS.get(groupe, "FFFFFFFF"))
        a.alignment = Alignment(horizontal="center")
        b = ws.cell(row=2, column=j, value=titre)
        b.font = Font(name="Arial", size=10, bold=True)
        b.fill = PatternFill("solid", fgColor=COULEURS.get(groupe, "FFFFFFFF"))
        b.alignment = Alignment(horizontal="center", wrap_text=True, vertical="center")
        b.border = bord

    for i, l in enumerate(lignes, 3):
        for j, (cle, (_g, _t, dec)) in enumerate(zip(cles, entetes), 1):
            v = l.get(cle)
            if v is None:
                continue
            c = ws.cell(row=i, column=j, value=v)
            if dec is not None:
                c.number_format = "0" if dec == 0 else "0." + "0" * dec

    ws.freeze_panes = "C3"
    ws.auto_filter.ref = "A2:%s%d" % (get_column_letter(len(cles)),
                                      max(2, len(lignes) + 2))
    larg = {"Joueur": 26, "Équipe": 22, "Compétition": 24, "Pays": 14,
            "Saison": 12, "Poste": 22}
    for j, cle in enumerate(cles, 1):
        t = entetes[j - 1][1]
        ws.column_dimensions[get_column_letter(j)].width = larg.get(t, 13)

    # --- onglet 2 : la sélection connue, et ce qu'on en a retrouvé
    ws2 = wb.create_sheet("Sélection Côte d'Ivoire")
    ws2["A1"] = ("Liste d'Hervé Renard de novembre 2026 (éliminatoires CAN 2027, Gambie), "
                 "complétée de quelques internationaux absents pour blessure. La colonne de "
                 "droite dit si le joueur a été retrouvé dans les données StatsBomb.")
    ws2["A1"].font = Font(name="Arial", size=9, italic=True, color="FF666666")
    ws2.merge_cells("A1:E1")
    for j, t in enumerate(["Joueur", "Poste", "Club (nov. 2026)", "Pays du club",
                           "Présent dans StatsBomb"], 1):
        c = ws2.cell(row=2, column=j, value=t)
        c.font = Font(name="Arial", size=10, bold=True)
        c.fill = PatternFill("solid", fgColor="FFE8EAF0")
        c.border = bord
    for i, (nom, poste, club, pays) in enumerate(SELECTION, 3):
        trouve = nn(nom) in noms
        for j, v in enumerate([nom, poste, club, pays, "oui" if trouve else "non"], 1):
            c = ws2.cell(row=i, column=j, value=v)
            if j == 5:
                c.font = Font(name="Arial", size=10, bold=True,
                              color="FF1B7F4B" if trouve else "FFB3261E")
    for j, w in enumerate([26, 14, 24, 20, 22], 1):
        ws2.column_dimensions[get_column_letter(j)].width = w
    ws2.freeze_panes = "A3"

    # --- onglet 3 : le dictionnaire des colonnes
    # Indispensable ici : avec une centaine de colonnes dont beaucoup portent
    # un libellé fabriqué automatiquement, il faut pouvoir remonter à la clé
    # StatsBomb exacte pour savoir ce qu'on lit.
    ws3 = wb.create_sheet("Dictionnaire")
    ws3["A1"] = ("Chaque colonne de l'onglet « Joueurs », sa clé StatsBomb exacte et le groupe "
                 "où elle a été rangée. « À classer » signale une métrique que le script n'a "
                 "pas su rattacher : elle est présente et exacte, seul son rangement est à revoir.")
    ws3["A1"].font = Font(name="Arial", size=9, italic=True, color="FF666666")
    ws3.merge_cells("A1:D1")
    for j, t in enumerate(["Groupe", "Colonne", "Clé StatsBomb", "Remplie ?"], 1):
        c = ws3.cell(row=2, column=j, value=t)
        c.font = Font(name="Arial", size=10, bold=True)
        c.fill = PatternFill("solid", fgColor="FFE8EAF0")
        c.border = bord
    r = 3
    for cle in mesures:
        g = groupe_de(cle)
        plein = cle not in vides
        for j, v in enumerate([g, libelle_de(cle), cle,
                               "oui" if plein else "VIDE"], 1):
            c = ws3.cell(row=r, column=j, value=v)
            if j == 1:
                c.fill = PatternFill("solid", fgColor=COULEURS.get(g, "FFFFFFFF"))
            if j == 4 and not plein:
                c.font = Font(name="Arial", size=10, bold=True, color="FFB3261E")
        r += 1
    for j, w in enumerate([14, 34, 46, 12], 1):
        ws3.column_dimensions[get_column_letter(j)].width = w
    ws3.freeze_panes = "A3"
    ws3.auto_filter.ref = "A2:D%d" % max(2, r - 1)

    # --- onglet 4 : la méthode
    ws4 = wb.create_sheet("Méthode")
    detail = sorted(vus.items(), key=lambda kv: -len(kv[1]))[:4]
    notes = [
        "Comment ce fichier a été fabriqué",
        "",
        "Source : StatsBomb, point d'entrée player_season_stats, via la licence du compte.",
        "Généré le : " + datetime.datetime.utcnow().strftime("%d/%m/%Y %H:%M UTC"),
        "Profondeur : les %d dernières saisons de chaque compétition couverte." % NB_SAISONS,
        "Lignes : %d, pour %d joueurs distincts." % (len(lignes), len(noms)),
        "Colonnes de mesure : %d retenues sur %d découvertes." % (len(mesures), nb_colonnes),
        "",
        "Identification des Ivoiriens",
        "StatsBomb ne donne pas le nom du pays, seulement un code numérique. Ce code a été",
        "identifié en cherchant des internationaux ivoiriens connus dans les données, puis en",
        "retenant le code porté par le plus de témoins distincts. Code retenu : %s." % code,
        "",
        "Détail du vote (code : nombre de témoins) :",
    ]
    for c, noms_c in detail:
        notes.append("   %s : %d — %s" % (c, len(noms_c), ", ".join(sorted(noms_c))))
    notes += [
        "",
        "Pourquoi certains internationaux ne servent pas de témoin",
        "Fofana, Koné, Diallo, Touré, Ouattara, Kamara sont des noms très répandus en Afrique",
        "de l'Ouest. Un homonyme malien ou guinéen aurait voté pour le mauvais pays. Ces",
        "joueurs figurent dans l'onglet « Sélection » et sont bien récoltés dans l'onglet 1 ;",
        "ils n'ont simplement pas servi à identifier le code.",
        "",
        "Le classement avec / sans ballon",
        "Chaque métrique est rangée par un jeu de règles appliquées dans l'ordre, la première",
        "qui correspond l'emportant. Les groupes : Identité, Avec ballon, Sans ballon, Duels,",
        "Discipline, Gardien. Duels et Discipline existent parce que forcer les duels aériens",
        "ou les cartons dans « avec » ou « sans ballon » aurait été arbitraire.",
        "Le rangement est une COMMODITÉ DE LECTURE, pas une vérité : une passe sous pression",
        "est rangée avec le ballon, mais elle décrit autant la pression subie. L'onglet",
        "« Dictionnaire » donne la clé exacte de chaque colonne pour que tu puisses juger.",
        "",
        "Les colonnes vides",
        "Toutes les colonnes exposées par la licence ont été conservées, même celles qui ne",
        "contiennent aucune valeur pour un seul joueur ivoirien — c'était la demande. Elles",
        "sont marquées « VIDE » dans le dictionnaire. Ne les confonds pas avec des zéros.",
        "",
        "Ce que le fichier ne contient pas",
        "La licence couvre une soixantaine de compétitions, surtout européennes. Les joueurs",
        "du championnat ivoirien, ou de championnats non couverts, n'y figurent pas.",
        "",
        "Lecture des colonnes",
        "Les valeurs suivies de « /90 » sont des cadences par 90 minutes, pas des totaux.",
        "Les pourcentages sont des fractions : 0,45 se lit 45 %.",
        "Un joueur ayant disputé peu de minutes a des cadences très instables : regarde",
        "toujours la colonne Minutes avant de comparer deux joueurs. Aucun seuil de minutes",
        "n'a été appliqué, c'était la demande.",
    ]
    gras = ("Identification des Ivoiriens",
            "Pourquoi certains internationaux ne servent pas de témoin",
            "Le classement avec / sans ballon",
            "Les colonnes vides",
            "Ce que le fichier ne contient pas",
            "Lecture des colonnes")
    for i, t in enumerate(notes, 1):
        c = ws4.cell(row=i, column=1, value=t)
        c.font = Font(name="Arial", size=10, bold=(i == 1 or t in gras))
    ws4.column_dimensions["A"].width = 100

    wb.save(SORTIE)
    print("\n%s écrit : %d lignes, %d joueurs, %d colonnes."
          % (SORTIE, len(lignes), len(noms), len(IDENTITE) + len(mesures)))


if __name__ == "__main__":
    main()
