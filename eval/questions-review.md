# Eval questions

50 questions about the FDA Food Code 2026: 40 the manual answers and 10 it doesn't. Drafted by Claude Code; every expected answer and page was checked against the page text in `data/processed/`. Page numbers are PDF page positions.

**Status:** approved November 25, 2026 and saved as `eval/questions.jsonl`.

**Notes:**

- **Wording and answers.** Rephrase anything that doesn't sound like your staff, and fix any expected answer you'd state differently.
- **Overlap with tuning.** Rows marked ⚑ are close to the 10 questions used to tune retrieval, so they may score a little better than unseen questions. Replace some of them if you want a stricter test.
- **Not covered.** For rows 41–50, I searched all 727 pages for each topic and found no mentions.
- **README.** If you keep AI-drafted questions, the README's "How this was built" note should say they were drafted by Claude Code and reviewed by you.

## Questions the manual answers

| # | Question | Expected answer | Page(s) | Section |
| --- | --- | --- | --- | --- |
| 1 | How long must food employees wash their hands? ⚑ | At least 20 seconds, using a cleaning compound in a handwashing sink. | 67 | 2-301.12 |
| 2 | Do staff need to wash their hands after using the restroom? | Yes. Food employees must clean their hands and exposed arms after using the toilet room. | 68 | 2-301.14 |
| 3 | Can kitchen staff wear rings or bracelets while preparing food? | No jewelry on the arms and hands while preparing food, except a plain ring such as a wedding band (and a medically necessary device covered by the ADA). | 70 | 2-303.11 |
| 4 | Can a cook wear nail polish while working with exposed food? | Not unless wearing intact gloves in good repair; the same applies to artificial fingernails. | 69, 70 | 2-302.11 |
| 5 | What kind of hair covering do food employees need? | Hair restraints such as hats, hair coverings or nets, beard restraints, and clothing that covers body hair, worn to keep hair from contacting exposed food. | 71 | 2-402.11 |
| 6 | Can employees drink from a cup at their workstation? | Only from a closed beverage container handled so it doesn't contaminate their hands, the container, or exposed food and equipment; otherwise only in designated areas. | 70 | 2-401.11 |
| 7 | Does the person in charge need a food safety certification? | Yes. The person in charge must be a certified food protection manager who passed a test in an accredited program (some minimal-risk establishments can be exempted). | 53 | 2-102.12 |
| 8 | What symptoms must food employees report to the person in charge? ⚑ | Vomiting, diarrhea, jaundice, sore throat with fever, or a lesion containing pus (such as a boil or infected wound) that is open or draining. | 56, 72 | 2-201.11 |
| 9 | What should the person in charge do if a food employee is vomiting or has diarrhea? | Exclude the employee from the food establishment, unless the symptom is from a noninfectious condition. | 59 | 2-201.12 |
| 10 | What temperature must hot food be held at? ⚑ | 57°C (135°F) or above (certain roasts may be held at 54°C / 130°F or above). | 100 | 3-501.16 |
| 11 | How cold must refrigerated food that needs temperature control be kept? ⚑ | 5°C (41°F) or less. | 100 | 3-501.16 |
| 12 | What temperature must chicken be cooked to? ⚑ | 74°C (165°F) or above for less than 1 second (instantaneous). | 91 | 3-401.11 |
| 13 | What internal temperature and time are required for hamburgers? | 68°C (155°F) for 17 seconds (non-intact meats), or an equivalent time and temperature from the code's chart. | 91 | 3-401.11 |
| 14 | How should raw meat be cooked in a microwave? | Rotated or stirred, covered, heated to at least 74°C (165°F) in all parts, then left to stand covered for 2 minutes. | 93, 94 | 3-401.12 |
| 15 | To what temperature must cooked and cooled food be reheated for hot holding? ⚑ | All parts must reach at least 74°C (165°F) for 15 seconds. | 96 | 3-403.11 |
| 16 | How quickly must cooked food be cooled? ⚑ | From 57°C (135°F) to 21°C (70°F) within 2 hours, and to 5°C (41°F) or less within a total of 6 hours. | 98, 99 | 3-501.14 |
| 17 | How fast must tuna salad made from room-temperature ingredients be cooled? | To 5°C (41°F) or less within 4 hours. | 99 | 3-501.14 |
| 18 | How long can ready-to-eat food made in-house be kept in the refrigerator? ⚑ | A maximum of 7 days at 5°C (41°F) or less, counting the day of preparation as day 1; it must be date marked if held more than 24 hours. | 100 | 3-501.17 |
| 19 | How long can food be left out of temperature control if we use time as the control? | Up to 4 hours. The food must be marked with the time 4 hours after it left temperature control, then cooked and served, served, or discarded by that time. | 103 | 3-501.19 |
| 20 | Can frozen food be thawed under running water? | Yes, if it is completely submerged under running water at 21°C (70°F) or below, with enough flow to float off loose particles. | 98 | 3-501.13 |
| 21 | How long must shellfish tags be kept? | 90 calendar days from the date recorded on the tag (when the last shellfish from the container was sold or served). | 80 | 3-203.12 |
| 22 | How must fish be frozen before it is served raw, such as for sushi? | At -20°C (-4°F) or below for 168 hours (7 days) in a freezer, or at -35°C (-31°F) or below until solid and then stored at that temperature for at least 15 hours (or another method in the code). | 95 | 3-402.11 |
| 23 | Can a restaurant serve an undercooked hamburger from its children's menu? | No. Food served undercooked from a children's menu may not contain comminuted (ground) meat. | 93 | 3-401.11 |
| 24 | How should wiping cloths for counters be stored between uses? | Held in a chemical sanitizer solution at the required concentration, and laundered daily. | 86 | 3-304.14 |
| 25 | Can staff touch ready-to-eat food with their bare hands? | No. They must use utensils such as deli tissue, spatulas, tongs, single-use gloves, or dispensing equipment (with limited exceptions). | 80, 81 | 3-301.11 |
| 26 | What water temperature is needed to sanitize dishes by hand in hot water? | 77°C (171°F) or above, with immersion for at least 30 seconds. | 132, 140 | 4-501.111, 4-703.11 |
| 27 | What final rinse temperature does a hot-water dishwasher need? | At least 82°C (180°F), or 74°C (165°F) for a stationary-rack single-temperature machine, and no more than 90°C (194°F). | 132 | 4-501.112 |
| 28 | What concentration should an iodine sanitizer solution be? | Between 12.5 and 25 mg/L, at a minimum of 20°C (68°F) and a pH of 5.0 or less (or as the manufacturer specifies). | 133 | 4-501.114 |
| 29 | How accurate must a food thermometer be? | Within ±1°C for Celsius or dual-scale thermometers, or ±2°F for Fahrenheit-only thermometers. | 119 | 4-203.11 |
| 30 | Where should the thermometer be placed in a refrigerator? | With its sensor in the warmest part of the refrigerated unit (the coolest part of a hot holding unit). | 123 | 4-204.112 |
| 31 | How often must utensils used with temperature-controlled food be cleaned during the day? | At least every 4 hours, with some exceptions. | 136 | 4-602.11 |
| 32 | How warm must the water at a handwashing sink be? | At least 29.4°C (85°F). | 149 | 5-202.12 |
| 33 | Can the handwashing sink be used to rinse utensils or dump water? | No. A handwashing sink may not be used for anything other than handwashing, and must stay accessible. | 151 | 5-205.11 |
| 34 | How long must a self-closing faucet at a handwashing sink run? | At least 15 seconds without needing to be turned on again. | 150 | 5-202.12 |
| 35 | How bright must the lighting be where cooks prepare food? | At least 540 lux (50 foot-candles) at surfaces where employees work with food or with equipment such as knives and slicers. | 167 | 6-303.11 |
| 36 | Are dogs allowed in a restaurant? | Live animals are generally not allowed. Exceptions include service animals in customer areas, patrol dogs with police or security officers, and fish in aquariums. | 170, 171 | 6-501.115 |
| 37 | What kind of door must a restroom on the premises have? | The toilet room must be completely enclosed with a tight-fitting, self-closing door. | 164 | 6-202.14 |
| 38 | Where can cleaning chemicals be stored? | Separated from food and equipment by spacing or partitioning, and not above food, equipment, utensils, linens, or single-service items (cleaners kept in warewashing areas are allowed if contamination is prevented). | 174 | 7-201.11 |
| 39 | How often must a food establishment be inspected? | At least once every 6 months (the interval can be longer under an approved HACCP plan or a risk-based schedule). | 188 | 8-401.10 |
| 40 | What must we do if the kitchen has a sewage backup? | Immediately stop operations (in the affected area) and notify the regulatory authority, because it may be an imminent health hazard. | 192 | 8-404.11 |

## Questions the manual doesn't answer (should get "not covered")

| # | Question |
| --- | --- |
| 41 | What is the federal minimum wage for food service workers? |
| 42 | After how many hours in a week must employees be paid overtime? |
| 43 | Are servers allowed to pool their tips? |
| 44 | How often must fire extinguishers be inspected? |
| 45 | What is the maximum occupancy allowed in the dining room? |
| 46 | How long a meal break must employees get during an 8-hour shift? |
| 47 | Do menus have to show calorie counts? |
| 48 | Is the employer required to provide health insurance to food employees? |
| 49 | Are carbon monoxide detectors required in the kitchen? |
| 50 | How many customer parking spaces must a restaurant provide? |

## Coverage by chapter

| Chapter | Questions |
| --- | --- |
| 2. Management and personnel | 9 |
| 3. Food | 16 |
| 4. Equipment, utensils and linens | 6 |
| 5. Water, plumbing and waste | 3 |
| 6. Physical facilities | 3 |
| 7. Poisonous or toxic materials | 1 |
| 8. Compliance and enforcement | 2 |
| Not covered | 10 |
