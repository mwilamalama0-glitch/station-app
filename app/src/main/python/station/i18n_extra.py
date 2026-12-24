# Setup-flow wording. Bemba and Nyanja are drafts: have a speaker check them. Tonga and Lozi fall back to English here.
K = ["Book bus tickets, send parcels and track your bus, all from your phone.", "Get started", "Next", "Skip",
     "Find your bus", "Choose where you are going and see buses, times and seats left.",
     "Pay with mobile money", "Pay safely with mobile money. No need to carry cash.",
     "Show your QR ticket", "Your ticket has a QR code and a serial number. Show it at the bus door.",
     "You're all set", "Everything is ready. You can change the language and look any time from the top bar.",
     "Start booking", "You can change this any time with the sun button at the top.",
     "Special offers", "Promo code (optional)", "Use code", "Valid until", "Promotion applied", "See all offers", "No offers right now. Please check again soon.", "Applied automatically"]
BEM = ["Shitisha amatikiti ya bus, tuma ifipe no kulondolola bus yobe, fyonse kuli fone.", "Tampa", "Ukonkapo", "Pita",
       "Londa bus yobe", "Sala ukuya ukwabula no kumona amabus, inshita na mapuna yasheleko.",
       "Pe ndalama pa mobile money", "Pe ndalama mu mutende pa mobile money. Takuli ukutwala ndalama.",
       "Penda tikiti yobe ya QR", "Tikiti yobe ilikwete QR code na serial number. Ipenda pa mwinshi wa bus.",
       "Fyonse fyaiminina", "Fyonse fyaiminina. Mulebalula ululimi no mulimo lyonse ukufuma pa kulu.",
       "Tampa ukushita", "Mulebalula ici lyonse ukupitila pa kabatani ka sana pa kulu.",
       "Ifya kutemwa", "Kodi ya promo (nga mwafwaya)", "Longeshe kodi", "Ilingile ukufika", "Promo yalongeshiwa", "Moneni fyonse", "Pali nomba takuli ifya kutemwa. Mwishibukisheko pa numa.", "Ilingile umwine"]
NYA = ["Gulani matikiti a basi, tumizani katundu ndi kutsatira basi yanu, zonse kuchokera pa foni.", "Yambani", "Chotsatira", "Dumphani",
       "Pezani basi yanu", "Sankhani kumene mukupita ndipo muwone mabasi, nthawi ndi mipando yotsala.",
       "Lipirani ndi mobile money", "Lipirani motetezeka ndi mobile money. Palibe chifukwa chonyamula ndalama.",
       "Onetsani tikiti yanu ya QR", "Tikiti yanu ili ndi QR code ndi serial number. Onetsani pa khomo la basi.",
       "Zonse zakonzeka", "Zonse zakonzeka. Mutha kusintha chilankhulo ndi mawonekedwe nthawi iliyonse pamwamba.",
       "Yambani kugula", "Mutha kusintha izi nthawi iliyonse ndi batani la dzuwa pamwamba.",
       "Zotsatsa zapadera", "Khodi ya promo (ngati muli nayo)", "Gwiritsani khodi", "Imagwira ntchito mpaka", "Kuchotsera kwagwiritsidwa", "Onani zotsatsa zonse", "Palibe zotsatsa pano. Yesaninso posachedwa.", "Imagwira yokha"]
FRA = ["Réservez des billets de bus, envoyez des colis et suivez votre bus, depuis votre téléphone.", "Commencer", "Suivant", "Passer",
       "Trouvez votre bus", "Choisissez votre destination et voyez les bus, les horaires et les places restantes.",
       "Payez avec Mobile Money", "Payez en toute sécurité avec Mobile Money. Pas besoin d'espèces.",
       "Présentez votre billet QR", "Votre billet a un code QR et un numéro de série. Présentez-le à la porte du bus.",
       "Tout est prêt", "Tout est prêt. Vous pouvez changer la langue et l'apparence à tout moment en haut de l'écran.",
       "Commencer à réserver", "Vous pouvez changer cela à tout moment avec le bouton soleil en haut.",
       "Offres spéciales", "Code promo (facultatif)", "Utilisez le code", "Valable jusqu'au", "Promotion appliquée", "Voir toutes les offres", "Aucune offre pour le moment. Revenez bientôt.", "Appliquée automatiquement"]
POR = ["Reserve bilhetes de autocarro, envie encomendas e acompanhe o seu autocarro, tudo no telemóvel.", "Começar", "Seguinte", "Saltar",
       "Encontre o seu autocarro", "Escolha o destino e veja autocarros, horários e lugares livres.",
       "Pague com dinheiro móvel", "Pague em segurança com dinheiro móvel. Sem precisar de dinheiro vivo.",
       "Mostre o seu bilhete QR", "O seu bilhete tem um código QR e um número de série. Mostre-o à porta do autocarro.",
       "Tudo pronto", "Tudo pronto. Pode mudar o idioma e o aspeto a qualquer momento na barra superior.",
       "Começar a reservar", "Pode mudar isto a qualquer momento com o botão do sol, no topo.",
       "Ofertas especiais", "Código promocional (opcional)", "Use o código", "Válido até", "Promoção aplicada", "Ver todas as ofertas", "Sem ofertas de momento. Volte em breve.", "Aplicada automaticamente"]
SWA = ["Kata tiketi za basi, tuma vifurushi na fuatilia basi lako, yote kupitia simu yako.", "Anza", "Endelea", "Ruka",
       "Tafuta basi lako", "Chagua unapokwenda na uone mabasi, saa na viti vilivyobaki.",
       "Lipa kwa pesa za simu", "Lipa kwa usalama kwa pesa za simu. Huhitaji kubeba pesa taslimu.",
       "Onyesha tiketi yako ya QR", "Tiketi yako ina msimbo wa QR na nambari ya serial. Ionyeshe mlangoni mwa basi.",
       "Kila kitu kiko tayari", "Kila kitu kiko tayari. Unaweza kubadilisha lugha na mwonekano wakati wowote juu ya skrini.",
       "Anza kukata tiketi", "Unaweza kubadilisha hili wakati wowote kwa kitufe cha jua juu.",
       "Ofa maalum", "Msimbo wa ofa (si lazima)", "Tumia msimbo", "Halali hadi", "Punguzo limetumika", "Tazama ofa zote", "Hakuna ofa kwa sasa. Tafadhali angalia tena hivi karibuni.", "Inatumika yenyewe"]
X = {c: dict(zip(K, v)) for c, v in (("bem", BEM), ("nya", NYA), ("fra", FRA), ("por", POR), ("swa", SWA))}
