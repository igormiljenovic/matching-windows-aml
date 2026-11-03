# Izvještaj za kapiju G1 (3.11.2026.)

Interni dokument. Svi rezultati su eksploratorni. Detalji i pravila su u `docs/PLAN_v4.md`.

## Ukratko

- **Slučajevi nisu uspjeli.** Kriterij (b) pada na sva 4 IBM skupa, pa se v4 u tom obliku gasi po pravilu napisanom prije rezultata.
- **Glavni nalaz je tempo.** v2 je jak kad pokušaji pranja traju kratko. Kad traju 6 puta duže, lift pada 2–5 puta.
- **Rez na blokove nije glavni uzrok.** Na istim redovima daje razliku od 1,27–1,52 puta.
- **ETH-Cryptopia nije upotrebljiv kao test.** Lista adresa ne govori ko je prao novac u testnom periodu.

## Šta sada znamo o padu s Medium na Large

Lift = koliko je puta AUPRC iznad nasumičnog rangiranja.

| Mjerenje | HI | LI |
|---|---|---|
| Medium, test | 91,7 | 62,6 |
| Medium usporen 6 puta, test | 33,3 (D = 2,76, djelimičan uzrok) | 13,9 (D = 4,50, jak uzrok) |
| Large cijeli, test | 22,0 | 8,8 |
| Large cijeli ubrzan 6 puta, test | 58,2 | nije rađeno |
| Large cijeli, validacija, obično / ubrzano | 25,0 / 77,5 (Medium: 87,6) | 13,6 / nije rađeno |
| Large segmenti s5 i s6, test | 13,6 | 8,0 |
| Isti redovi s5 i s6, cijeli split | 20,7 (1,52 puta) | 10,2 (1,27 puta) |

**Čitanje:**
- Tempo djeluje u oba smjera. Isti detektor na istom saobraćaju mijenja lift 2,6–3,1 puta samo promjenom brzine pokušaja na HI.
- Na validaciji ubrzani HI-Large skoro dostiže Medium, iako ima 6 puta više redova, pa veličina skupa nije potrebna kao objašnjenje. Na testu dostiže 58 od 92. Vjerovatan razlog je što tu samo 44% pozitivnih pripada pokušajima, ali to objašnjenje je napisano poslije gledanja rezultata.
- Za LI imamo samo usporavanje, jer je ubrzan samo HI-Large.
- v3 nije otporniji na tempo od v2 (D = 2,75 i 3,67).

**Ograda:** pravilo za ubrzanje ("približi se liftu 92") nema brojčani prag, pa je ovo moje čitanje, a ne automatska presuda. Uslov da f = 6 liči na Large nije sasvim ispunjen (2,73 tx po pokušaju prema oko 1,9).

## Kapija G1

| Kriterij | HI-Small | LI-Small | HI-Medium | LI-Medium | Presuda |
|---|---|---|---|---|---|
| a. Najveća komponenta ≤ 10% | 0,92% | 0,50% | 1,83% | 0,16% | Prolazi |
| b. Koncentracija ≥ 2 | 1,05 | 0,97 | 1,24 | 1,09 | **Ne prolazi** |
| c. AUPRC slučajeva prema najboljem od v2, v3 | 0,053 / 0,108 | 0,008 / 0,024 | 0,049 / 0,116 | 0,004 / 0,033 | Ne prolazi |
| d. Pokušaji u prvih 100 slučajeva, prema najboljem od v2, v3 | 48 / 91 | 15 / 31 | 282 / 522 | 8 / 60 | Ne prolazi |

Padaju i (e) spori tempo i (f) šteta van IBM-a. Pragovi nisu mijenjani.

**Zašto ne rade:** kandidati koji se povežu preko računa nisu češće pranje od ostalih kandidata (odnos oko 1). Povezivanje ne donosi novu informaciju.

## Ostale provjere

- **Regresija:** v2 se reproducira. Razlike AUPRC-a su najviše 0,34% na svih 8 skupova.
- **Seedovi (E4):** najveća promjena AUPRC-a je 6,6% (TransXion), ostalo do 2,1%. Prag je 10%, pa v2 prolazi.
- **Transakcije van pokušaja (E8):** dodiruju račune pokušaja u najviše 1,7% slučajeva, a čine 35–38% pozitivnih na HI i 70–77% na LI. Varijanta "Proširenje" otpada.
- **Kalibracija na cijelom Large:** udio p ≤ 0,001 je dobar (0,094% i 0,100%). Alarmi prolaze na HI-Large (30, od toga 26 tačnih), a ne prolaze na LI-Large (18, od toga 5 tačnih).

## ETH-Cryptopia (samo brojanje, bez detektora)

- Jedan novčanik nosi 93,8% redova koji diraju labele: 75.689 pošiljalaca za tri dana, sve proslijeđeno u 8 redova. To izgleda kao sama krađa.
- Bez njega aktivnost je ista prije i poslije hakovanja: oko 49 i 54 reda dnevno.
- Aktivno je samo 8,4% adresa, a od dana hakovanja 4,1%. Skoro polovina tih adresa bila je aktivna i prije hakovanja.
- Novčanik druge krađe (1.675,89 ETH od 17.275 pošiljalaca, slaže se s izvještajima) nije na listi.
- Aktivnost se proteže od 2017. do 2020, s vrhom skoro godinu dana poslije hakovanja. Repozitorij ne objašnjava kako je lista napravljena.

**Preporuka:** skup ne ulazi među porodice. Tada prema dodatku A plana v4 mora proći na obje preostale porodice (Tide i AMLGentex), a rad izričito kaže da testa na stvarnom pranju nema.

## Šta dalje

**Sigurna verzija rada ide u svakom slučaju** i ne zavisi od ove odluke: replikacija, tempo, curenje u AMLGentex adapteru, kalibracija, ograničenja.

**Pitanje je postoji li drugi oblik v4.** Dva kandidata, oba nove hipoteze poslije viđenih rezultata:

1. **Duži prozor (E11).** v2 traži ranije transakcije samo 48 h unazad, a na Large pokušaji traju 6 puta duže. Jedan parametar, bez novog koda i nove kalibracije.
2. **Rang-fuzija kanala (E10).** Prosječni relativni AUPRC 0,733 prema 0,523 za v2. AUPRC je bolji na 4 od 8 skupova (SAML-D 3,6 puta, TransXion 2,3 puta), a R@1% na 6 od 8. Ali na HI-Medium i LI-Medium gubi 17% i 22%, a vrh liste slabi (P@100 0,75 prema 0,98). Treba joj i nova kalibracija.

**Dopuna, pilot za duži prozor (3.11., validacija, AUPRC, samo mali IBM skupovi):**

| Skup | 48 h | 96 h | 288 h |
|---|---|---|---|
| HI-Small usporen | 0,048 | 0,076 | 0,088 |
| LI-Small usporen | 0,007 | 0,019 | 0,021 |
| HI-Small | 0,108 | 0,144 | 0,130 |
| LI-Small | 0,024 | 0,047 | 0,039 |

Oba prozora prolaze pravilo pilota. Najbolji prozor raste s trajanjem pokušaja. Rang-fuzija na usporenim skupovima skoro ne mijenja AUPRC. Cijena dužeg prozora je kašnjenje alarma, do 4 odnosno 12 dana.

**Preporuka:** jedna validaciona runda, pa odluka po kapiji N1–N4 iz odjeljka 7 plana, koja je upisana prije tih rezultata. Ako ne prođe, ostajemo na sigurnoj verziji. Ako prođe, slijede zamrzavanje do 24.11. i svježi test. Moja gruba procjena, ne mjerenje: jasan uspjeh na obje porodice ima oko 15–25%, jer na AMLGentexu treba pobijediti i MIDAS-R. Djelimičan rezultat, npr. samo na Tide, vjerovatniji je.
