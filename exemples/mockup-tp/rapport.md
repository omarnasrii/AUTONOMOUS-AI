---
title: "Compte rendu — TP 1 : Calcul de sous-réseaux IPv4"
author: Nom Prénom
date: 2026-11-30
---

**Groupe :** A  
**Module :** Réseaux — AUTONOMOUS_IA

## 1. Objectif

Écrire un programme qui reçoit une adresse IPv4 en notation CIDR.
Le programme affiche l'adresse réseau, le masque, la plage d'hôtes et
l'adresse de broadcast.

## 2. Matériel et environnement

| Élément | Détail |
|---|---|
| Machine | Fedora 45 (KDE, Wayland) |
| Langage | Python 3.15 |
| Bibliothèque | `ipaddress` (bibliothèque standard) |
| Éditeur | VS Code |

## 3. Manipulations

### 3.1 Écriture du programme

Le programme se trouve dans `sousreseau.py`. Il utilise le module standard
`ipaddress` pour éviter de calculer le masque à la main.

![Code source du programme](figures/code-sousreseau.png)

*Figure 1 — code du programme (24 lignes).*

**Explication du code :**

- La fonction `informations(cidr)` reçoit une chaîne, par exemple
  `"192.168.10.37/26"`.
- `ipaddress.ip_interface(cidr).network` renvoie l'objet réseau. Il calcule
  l'adresse réseau et le masque automatiquement.
- Le dictionnaire retourné contient les six valeurs demandées.
- `num_addresses - 2` retire l'adresse réseau et le broadcast. Le reste est le
  nombre d'hôtes utilisables.

### 3.2 Première exécution

Nous exécutons le programme avec `192.168.10.37/26` (masque `/26`).

![Résultat de la première exécution](figures/resultat-26.png)

*Figure 2 — sortie du programme pour un masque /26.*

**Explication du résultat :**

- Adresse réseau : `192.168.10.0`. Le masque `/26` fait 64 adresses.
- Masque décimal : `255.255.255.192`.
- Plage d'hôtes : `192.168.10.1` à `192.168.10.62`. Cela fait **62** hôtes.
- Broadcast : `192.168.10.63`.

### 3.3 Deuxième exécution

Nous relançons le programme avec `192.168.10.37/30` pour vérifier un masque
plus petit.

![Résultat de la deuxième exécution](figures/resultat-30.png)

*Figure 3 — sortie du programme pour un masque /30.*

**Explication du résultat :**

- Adresse réseau : `192.168.10.36`.
- Masque décimal : `255.255.255.252`.
- Plage d'hôtes : `192.168.10.37` à `192.168.10.38`. Cela fait **2** hôtes.
- Le résultat confirme la règle `2^(32 - préfixe) - 2`.

## 4. Résultats

| Test | Entrée | Hôtes attendus | Hôtes obtenus | Statut |
|---|---|---|---|---|
| Masque /26 | 192.168.10.37/26 | 62 | 62 | Conforme |
| Masque /30 | 192.168.10.37/30 | 2 | 2 | Conforme |

Les deux tests sont conformes. Le programme calcule correctement le masque et
la plage d'hôtes.

## 5. Difficultés rencontrées

- La conversion du préfixe CIDR en masque décimal demande un calcul manuel.
  Le module `ipaddress` résout ce problème.
- Attention aux masques `/31` et `/32`. La formule `num_addresses - 2` ne
  s'applique pas à ces cas spéciaux.

## 6. Conclusion

Le programme remplit l'objectif. Il calcule les informations d'un sous-réseau
pour tout préfixe IPv4. Deux tests valident le résultat. La bibliothèque
standard `ipaddress` rend le code court et fiable.
