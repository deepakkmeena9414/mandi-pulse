Fixed the MP-46 separator glyph. Anek’s source font classifies U+00B7 as a combining mark, so HarfBuzz zeroed its advance despite a width of 391 font units. The regenerated Latin subset classifies it as a base glyph and preserves that width.

At 32 px in Chromium, the dot’s advance went from **0 to 6.266 px**, with **6.781 px** of space on each side. I regenerated and inspected all five English screenshots with separators. At 320 px, the wider separators cause the lot confirmation’s question mark to wrap onto its own line. [Browser evidence](web/evidence/national-picker/README.md)

`test_middle_dot_keeps_its_advance_when_shaped` failed at 0 font units before the fix and passed at 391 after it. Lint, typecheck, all 318 Vitest tests, and both the pilot and national builds passed.

The largest cold first comparison was **144,639 bytes**, 361 bytes under budget. WOFF2 sizes were Latin **6,328 B** (down from 6,364 B), Hindi **8,716 B**, numerals **2,228 B**, rupee **1,104 B**, and Noto Devanagari **40,176 B**.

Updated the existing MP-46 Review row with the session link. [Evidence index](EVIDENCE.md)