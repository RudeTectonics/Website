# PARALLAX — Professional Project Inventory

Normalised from *Gustavo Bustamante – Project List.pdf* (18 projects) and *Open Gustavo_Bustamante_Portfolio.pdf*
(7 projects). Five projects appear in both; two appear only in the portfolio. **Verified count: 20 distinct projects.**

The machine-readable registry is `app/src/content/portfolio.json` (schema below). Nothing in it is shown publicly
except the Javits Center pilot, whose figures are labelled with their source. Contact details from the portfolio are
excluded. Only information stated in the two documents (or, for Javits, in the public sources cited) is recorded;
empty fields mean "not stated", not "none".

> Note: this repository is public. The inventory below is therefore visible on GitHub. It contains only career facts
> from the supplied documents (no contact details). Ask if you would prefer it kept outside the repository.

## Inventory

| # | ID | Project | Location | Typology | Status | Area | Value | Completion | Certification | Source |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `javits` | Jacob K. Javits Convention Center Expansion | New York, NY (Hudson Yards, Manhattan) | Convention and exhibition center | completed | 1,200,000 SF | $1.5 billion (public sources); $1.4 billion in Project List | 2021 (construction completion announced May 2021; rooftop farm and pavilion opened September 2021) | LEED Gold (Project List; not independently verified) | Both |
| 2 | `lvcc-west-hall` | Las Vegas Convention Center – West Hall Expansion | Las Vegas, NV | Convention center | not-stated | 1,400,000 SF | $600 million | — | — | Project List |
| 3 | `mercedes-benz-stadium` | Mercedes-Benz Stadium – Premium Spaces | Atlanta, GA | Stadium | not-stated | 1,800,000 SF | $1.6 billion | — | LEED Platinum | Both |
| 4 | `beverly-hills-high-school` | Beverly Hills High School | Beverly Hills, CA | Education (portfolio: Higher Education) | not-stated | 510,000 SF | $250 million | — | — | Both |
| 5 | `amador` | Amador Convention Center (Panama Convention Center) | Panama City, Panama | Convention center | not-stated | 58,000 m² (Project List); 625,000 SF (Portfolio) | $193 million | — | — | Both |
| 6 | `zhumadian` | Zhumadian International Convention and Exhibition Center | Zhumadian, China | Exhibition center | not-stated | 120,000 m² total space; 23.3 ha site (Project List); 1,200,000 SF (Portfolio) | $2 billion | — | — | Both |
| 7 | `charlotte-cc` | Charlotte Convention Center Expansion | Charlotte, NC | Convention center | not-stated | 860,000 SF | $110 million | — | — | Project List |
| 8 | `charleston-coliseum` | Charleston Coliseum & Convention Center | Charleston, WV | Coliseum and convention center | not-stated | 284,000 SF | $100 million | — | LEED (level not stated) | Project List |
| 9 | `governors-lake` | Governors Lake Arena, Practice Facility and Mixed-Use District | Peachtree Corners, GA | Arena and mixed-use district | completed | — | — | 2020 | — | Project List |
| 10 | `st-anthony` | St. Anthony Athletic Complex | Long Beach, CA | Athletic facilities (renovation) | not-stated | — | $13.5 million (phased program) | — | — | Project List |
| 11 | `atlanta-united-training` | Children's Healthcare of Atlanta Training Ground – Atlanta United FC | Marietta, GA | Sports training facility | completed | 30,000 SF facility; 33-acre campus | — | 2017 | LEED Silver | Project List |
| 12 | `tysons-galleria` | Tysons Galleria – Anchor Store Redevelopment | McLean, VA | Retail redevelopment | completed | 250,000 SF | — | 2023 | — | Project List |
| 13 | `marriott-marquis-dc` | Marriott Marquis Washington, DC | Washington, DC | Hotel | completed | — | — | 2014 | — | Project List |
| 14 | `courtyard-residence-inn-dc` | Courtyard & Residence Inn Washington Downtown / Convention Center | Washington, DC | Hotel and residential | completed | 360,500 SF hotel; 222,500 SF residential | — | 2019 | — | Project List |
| 15 | `benton-cc` | Benton Convention Center – Renovation and Expansion | Winston-Salem, NC | Convention center (renovation and expansion) | completed | 165,000 SF renovation; 13,000 SF addition | — | 2017 | — | Project List |
| 16 | `1200-peachtree` | 1200 Peachtree Street – Promenade Central | Atlanta, GA | Commercial (renovation) | completed | 32,000 SF | — | 2023 | — | Project List |
| 17 | `foothill-recovery` | Foothill Recovery Outpatient Center | Location not stated (site at Foothill Blvd. and Vinedo Ave.) | Healthcare – outpatient recovery | not-stated | 5,800 SF on an 11,260 SF site | $9,185,000 | — | — | Project List |
| 18 | `penn-street-recovery` | Penn Street Withdrawal and Recovery Center | Location not stated (site at Penn St. and Fair Oaks Ave.) | Healthcare – residential withdrawal | not-stated | 5,100 SF on a 7,400 SF site | $5,115,000 | — | — | Project List |
| 19 | `longgang` | Longgang International Arts Center | Shenzhen, China | Arts center | competition | 3,000,000 SF | — | — | — | Portfolio |
| 20 | `guangzhou` | Guangzhou Convention Center | Guangzhou, China | Convention center | competition | 15,000,000 SF | — | — | — | Portfolio |

Status values: `completed` (a completion year is stated), `competition` (described as a competition entry),
`not-stated` (the documents give no status). Nothing was inferred beyond that.

## Discrepancies and open questions

- **Jacob K. Javits Convention Center Expansion**: Value: $1.4 billion (Project List) vs $1.5 billion (Portfolio). Public sources (BDC, NY Governor's office) state $1.5 billion; displayed as $1.5 billion. Ballroom / special event space: 55,000 SF (Portfolio) vs 54,000 SF (BDC). LEED Gold appears only in the Project List; not confirmed in the sources consulted.
- **Beverly Hills High School**: Program: "Higher Education" (Portfolio) for a high school; typology needs confirmation.
- **Amador Convention Center (Panama Convention Center)**: Area units differ (58,000 m² ≈ 624,000 SF); consistent within rounding.
- **Zhumadian International Convention and Exhibition Center**: Size: 120,000 m² (≈1,290,000 SF) in Project List vs 1,200,000 SF in Portfolio.
- **Longgang International Arts Center**: Appears only in the Portfolio. Status inferred as competition from "competition entry"; confirm.
- **Guangzhou Convention Center**: Appears only in the Portfolio. Status inferred as competition; confirm.

## Schema (`portfolio.json`)

| Field | Meaning |
|---|---|
| `id` | Stable identifier used across the codebase |
| `name`, `location`, `typology` | As stated in the sources |
| `status` | `completed` · `competition` · `concept` · `under-development` · `not-stated` |
| `area`, `value`, `completion`, `certifications` | As stated; conflicting values are both recorded |
| `description` | Portfolio text, lightly normalised |
| `responsibilities` | The architect's own documented contributions |
| `teamCredits` | Other firms credited in public sources (Javits only so far) |
| `facts` | Other stated statistics |
| `sources` | Document pages and URLs |
| `assets` | Approved media and model references (none yet) |
| `modelingStatus` | `not-started` · `reconstruction-pilot` · `reconstruction-complete` |
| `publication` | `not-approved` · `approved` |
| `verification` | `source-documents-only` · `partially-verified-public-sources` · `verified` |
| `discrepancies` | Conflicts between sources |

## Phase plan

Only **Javits** is modelled in Phase 1.1 (pilot). The other 19 are registered for later phases following
`ARCHITECTURAL_MODELING_STANDARD.md`.
