# Izvještaj za kapiju N1–N4 (4.11.2026.)

Interni dokument. Sve je na validacionim periodima već viđenih skupova, dakle eksploratorno. Pravila su u `docs/PLAN_v4.md`, odjeljak 7, a sirove brojke u `docs/n_gate.json`.

## Ukratko

- **Kapija ne prolazi, ishod je D iz odjeljka 8.** Nema zamrzavanja v4 ni svježeg testa.
- **Duži prozor nije opšte rješenje.** Pomaže na IBM skupovima (do 4,8 puta na Large), a šteti na TransXionu, Tideu i AMLGentexu (0,55, 0,06–0,08 i 0,56–0,57 puta pri 28 dana).
- **Fuzija ne rješava spori tempo.** Izabrani `rrf_fans` je 1,33 puta iznad v2 u prosjeku, ali na razvučenom Mediumu ostaje ispod v2, a na Tideu gubi 34%.
- **Nijedan od 20 kandidata ne ispunjava N2, N3 i N4 zajedno,** ni kad se pravilo izbora zanemari.

## Čitanje

| Kriterij | Prag | `rrf_fans` | Prolazi |
|---|---|---|---|
| N1 | Najbolji prosjek, razlika do 2% ide jednostavnijem | 0,632; prag 0,619, `rrf_core` 0,611 | izabran |
| N2 | ≥ 1,1 × v2 (0,475) | 1,33 × | da |
| N3 | ≥ v2 na ≥ 3/4 razvučena skupa | 1,16; 1,88; 0,87; 0,57 (2/4) | **ne** |
| N4 | Omjer prema v2 ≥ 0,9 po porodici | Tide 0,66; AMLGentex 1,27 | **ne** |

## Prosječni relativni AUPRC po porodici

| Metoda | Prosjek | IBM | IBM-Large | TransXion | SAML-D | Tide | AMLGentex |
|---|---|---|---|---|---|---|---|
| `rrf_fans` | 0,632 | 0,74 | 0,21 | 0,76 | 0,59 | 0,58 | 0,93 |
| `rrf_core` | 0,611 | 0,59 | 0,25 | 0,33 | 0,87 | 0,98 | 0,64 |
| `rrf_all` | 0,610 | 0,61 | 0,20 | 1,00 | 0,47 | 0,46 | 0,93 |
| `cauchy_core` | 0,579 | 0,48 | 0,25 | 0,30 | 0,89 | 0,86 | 0,70 |
| `cauchy_all` | 0,574 | 0,47 | 0,20 | 0,88 | 0,48 | 0,40 | 1,00 |
| `minrank_core` | 0,551 | 0,43 | 0,25 | 0,30 | 1,00 | 0,77 | 0,56 |
| `minrank_all` | 0,541 | 0,44 | 0,18 | 0,91 | 0,51 | 0,39 | 0,81 |
| `rrf_core_w96` | 0,537 | 0,72 | 0,32 | 0,26 | 0,92 | 0,44 | 0,56 |
| `v2multi_96_672` | 0,515 | 1,00 | 0,86 | 0,09 | 0,35 | 0,29 | 0,49 |
| `v2multi_96_288` | 0,490 | 1,00 | 0,62 | 0,09 | 0,34 | 0,37 | 0,52 |
| `rrf_core_w288` | 0,478 | 0,67 | 0,46 | 0,20 | 0,93 | 0,11 | 0,49 |
| `v2` | 0,475 | 0,62 | 0,22 | 0,15 | 0,24 | 0,89 | 0,73 |
| `rrf_v2_v3` | 0,473 | 0,64 | 0,20 | 0,17 | 0,17 | 0,90 | 0,76 |
| `v2_w96` | 0,467 | 0,97 | 0,36 | 0,09 | 0,27 | 0,52 | 0,59 |
| `tier_10000` | 0,467 | 0,65 | 0,23 | 0,16 | 0,14 | 0,85 | 0,76 |
| `rrf_core_w672` | 0,464 | 0,67 | 0,55 | 0,18 | 0,87 | 0,07 | 0,46 |
| `v2_w672` | 0,460 | 0,88 | 1,00 | 0,08 | 0,32 | 0,06 | 0,41 |
| `tier_1000` | 0,456 | 0,69 | 0,22 | 0,16 | 0,09 | 0,80 | 0,78 |
| `v2_w288` | 0,435 | 0,88 | 0,69 | 0,08 | 0,35 | 0,13 | 0,47 |
| `tier_100` | 0,431 | 0,61 | 0,16 | 0,17 | 0,08 | 0,79 | 0,78 |
| `v3` | 0,394 | 0,43 | 0,14 | 0,14 | 0,08 | 0,79 | 0,78 |
| `rrf_v2_struct` | 0,336 | 0,38 | 0,16 | 0,14 | 0,12 | 0,49 | 0,73 |

## Ograničenja

- Sintetički skupovi, u najvećem dijelu iz istih generatora, i već viđeni podaci.
- Prag i pravilo izbora nisu mijenjani. Prozor od 672 h i `v2multi` dodani su poslije prve runde, prije rezultata prozora van pilot skupova, što je zabilježeno u dodatku B plana.
- Skorovi priliva i lanca stižu naknadno, pa su prozori mjereni kao pregled unazad, a kašnjenje do dužine prozora nije uračunato. Otkazana provjera bodovanja po dolasku to nije izmjerila.
- Fuzija je na dijelu skupova bila viđena prije nego što je kapija upisana.
