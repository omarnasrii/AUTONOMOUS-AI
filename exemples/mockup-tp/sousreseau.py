"""Calcul des informations d'un sous-réseau IPv4.

Exemple de TP : à partir d'une adresse en notation CIDR, afficher
l'adresse réseau, le masque, la plage d'hôtes et le broadcast.
"""
import ipaddress


def informations(cidr):
    """Retourne un dictionnaire des informations du sous-réseau."""
    reseau = ipaddress.ip_interface(cidr).network
    return {
        "adresse réseau": str(reseau.network_address),
        "masque": str(reseau.netmask),
        "premier hôte": str(reseau.network_address + 1),
        "dernier hôte": str(reseau.broadcast_address - 1),
        "broadcast": str(reseau.broadcast_address),
        "nombre d'hôtes": reseau.num_addresses - 2,
    }


if __name__ == "__main__":
    for cle, valeur in informations("192.168.10.37/26").items():
        print(f"{cle:16} : {valeur}")
