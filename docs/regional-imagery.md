# Regional imagery

The illustrations are original Mandi Pulse drawings made for the v10 palette.
The Commons photographs retain their listed licence. Mandi Pulse resized them
to 1,280 px wide, recompressed them as JPEG and removed embedded metadata. The
640 px variants are derived locally from those reviewed JPEGs with macOS
`sips`. The publisher strips metadata and caps each variant at 36,000 bytes.

The manifest uses paths relative to the app base. Each published illustration
and photo filename includes the first 10 hexadecimal digits of its SHA-256,
so a change to the bytes gives the asset a new URL. Every entry has an `art` path
and a `place` object with reviewed `en` and `hi` names.
Entries with photography also supply `photo`, `width` and `height` in pixels,
`photoSmall` (with its own `path`, `width` and `height`), `title`, `credit`,
`licence` (with `name` and `url`) and `source` (the Commons file page). An
optional `attribution` field records creator-specified credit.

Today uses the selected district’s state on every screen width and loads the
artwork after the comparison has painted. Welcome uses the saved state or
Madhya Pradesh. It shows the place name with the in-shell furrows and uses
regional artwork from the active shell cache after its sample has painted.
Screens below
768 CSS px and touch-first devices use the small variant at every pixel density.
Wider screens with a fine pointer choose a variant using the rendered width
and pixel density. Save-Data,
slow-2g and 2g use line art alone, as do missing or failed photos. The
manifest, drawings and both photo sizes are optional and stay outside the
service worker’s installation cache.

The band gives the localized place name, photographer, creator-specified
credit when present, source, licence and resize note. About lists the Commons
file title and credits both variants.

## Replace a photograph

From the repo root on macOS, stage candidates for a single region (replace
`mp` with the registry ID). The collector requires `sips` and writes candidates
and metadata to the directory you give it.

```sh
review_dir=$(mktemp -d)
python3 scripts/regions/fetch_commons.py --output "$review_dir" --state mp
```

Inspect the JPEG at full size and inspect its `review.json` entry. Verify the
location, author, licence, creator-specified attribution and any restrictions.
Choose a photo whose main subject is the place, with no identifiable people
featured. Add a short display name for the location to the staged candidate's
`place` field, for example `{"en":"Vedh Shala, Ujjain","hi":"वेधशाला, उज्जैन"}`.
To choose a specific Commons file, repeat the collection command with
`--file 'File:Exact Commons filename.jpg'`. To skip a candidate during
search, repeat it with `--exclude 'File:Exact Commons filename.jpg'`.
Collection stops on the first unsuccessful HTTP status or network error.
Use an explicit `--state` for each remaining region when resuming.

Publish only after visual and metadata review. Repeat `--state` for multiple
approved files. The publisher checks the staged SHA-256, writes the versioned
assets, updates the manifest, inventory and credits, and removes superseded
files from the public tree.

```sh
python3 -m scripts.regions.publish_review --review-dir "$review_dir" --state mp
python3 -m unittest scripts.regions.test_regions
```

To replace a drawing, put the reviewed SVG at `web/public/regions/art/mp.svg`
and run `python3 -m scripts.regions.publish_review` without photo approvals.
The publisher turns the draft into the versioned public file.

## Remove a photograph

Identify the registry ID from the Commons source URL, save the rights holder’s
request privately and run the removal command. It records both JPEGs’ full
SHA-256 hashes in `scripts/regions/withdrawn.json`, removes the photos and their credit,
and keeps the local illustration. Commit the updated withdrawal list with the
manifest and reviewed credits. Validate and redeploy the updated site. Pages
records each region’s verified full and compact hashes together at publication.
A withdrawal of either hash excludes both sizes from current and retained
files, including on rollback. For older records, Pages checks matching photos
in pairs already required for deployment.
Ordinary photo replacements leave this list unchanged.

If the affected photo was already replaced, add the full SHA-256 of each
published variant from the archived pairs’ verified inventories. Keep prior entries.
For copies in historical Release ZIPs, CDN caches or offline browser storage,
coordinate removal or invalidation separately.

```sh
python3 -m scripts.regions.publish_review --remove mp
python3 -m unittest scripts.regions.test_regions
```

## Image inventory

`SVG` shows source bytes and gzip level 6 bytes. Photo sizes are bytes on disk.

| State or UT | Original illustration | SVG bytes / gzip | Commons photograph | Licence | Author / requested attribution | JPEG bytes (1,280 / 640 px) |
| --- | --- | ---: | --- | --- | --- | ---: |
| Andaman and Nicobar Islands | Ross and Smith Islands sandbar | 2,435 / 913 | [Ross and Smith island, Andaman Nicobar Island.jpg](<https://commons.wikimedia.org/wiki/File:Ross_and_Smith_island%2C_Andaman_Nicobar_Island.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Singhabhinav7 | 104,742 / 28,404 |
| Andhra Pradesh | Araku Valley coffee slopes | 2,620 / 999 | [Araku Agricultural fields.jpg](<https://commons.wikimedia.org/wiki/File:Araku_Agricultural_fields.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Kalyanmurthy_Hyd | 112,231 / 27,979 |
| Arunachal Pradesh | Ziro Valley rice paddies | 2,237 / 979 | [Ziro valley of Aruncahl in summer season.jpg](<https://commons.wikimedia.org/wiki/File:Ziro_valley_of_Aruncahl_in_summer_season.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Arunachal2007 | 95,267 / 26,278 |
| Assam | Assam tea garden | 2,058 / 839 | [Tea garden of Assam.jpg](<https://commons.wikimedia.org/wiki/File:Tea_garden_of_Assam.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Vikramjit Kakati | 99,484 / 29,919 |
| Bihar | Rajgir’s hills and ropeway | 2,944 / 1,026 | [Saptaparni Caves, Rajgir.jpg](<https://commons.wikimedia.org/wiki/File:Saptaparni_Caves%2C_Rajgir.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | RohitKrBiharSharif | 101,425 / 31,307 |
| Chhattisgarh | Chitrakote Falls | 2,087 / 945 | [The Chitrakote Falls.jpg](<https://commons.wikimedia.org/wiki/File:The_Chitrakote_Falls.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Shaswat Nimesh | 96,223 / 31,137 |
| Chandigarh | Sukhna Lake and the Shivaliks | 2,303 / 931 | [Sukhna Lake Chandigarh Evening.jpg](<https://commons.wikimedia.org/wiki/File:Sukhna_Lake_Chandigarh_Evening.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Navneet Sharma | 91,172 / 33,418 |
| Dadra and Nagar Haveli and Daman and Diu | Diu Fort from the sea | 1,830 / 776 | [Diu fort Diu india.jpg](<https://commons.wikimedia.org/wiki/File:Diu_fort_Diu_india.jpg>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Sumit sharma | 103,995 / 29,446 |
| Delhi | India Gate and its gardens | 2,496 / 936 | [India Gate - Delhi (37282946605).jpg](<https://commons.wikimedia.org/wiki/File:India_Gate_-_Delhi_(37282946605).jpg>) | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/) | Mike_fleming from London, England | 90,510 / 26,143 |
| Goa | Chapora Fort and the estuary | 2,375 / 875 | [Fort Chapora 26012016.jpg](<https://commons.wikimedia.org/wiki/File:Fort_Chapora_26012016.jpg>) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | Nikhilb239 | 95,732 / 32,312 |
| Gujarat | White Rann of Kutch | 1,411 / 688 | [White Rann of Kutch - Landscape.jpeg](<https://commons.wikimedia.org/wiki/File:White_Rann_of_Kutch_-_Landscape.jpeg>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Manojkhurana | 86,383 / 28,513 |
| Himachal Pradesh | Kinnaur apple orchard | 3,744 / 969 | [Orchards in snow, Sangla, Himachal Pradesh, India.jpg](<https://commons.wikimedia.org/wiki/File:Orchards_in_snow%2C_Sangla%2C_Himachal_Pradesh%2C_India.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | UnpetitproleX | 103,191 / 27,535 |
| Haryana | Morni Hills and Tikkar Taal | 2,407 / 908 | [Morni Hills and Tikkar Taal, Haryana, India - 6.jpeg](<https://commons.wikimedia.org/wiki/File:Morni_Hills_and_Tikkar_Taal%2C_Haryana%2C_India_-_6.jpeg>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Manojkhurana | 93,999 / 32,217 |
| Jharkhand | Hundru Falls | 1,936 / 910 | [Hundru Falls, Jharkhand, India 3.jpg](<https://commons.wikimedia.org/wiki/File:Hundru_Falls%2C_Jharkhand%2C_India_3.jpg>) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Kingshuk Mondal | 115,561 / 28,909 |
| Jammu and Kashmir | Dal Lake and the Zabarwan hills | 2,018 / 897 | [Srinagar pano.jpg](<https://commons.wikimedia.org/wiki/File:Srinagar_pano.jpg>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | KennyOMG | 107,452 / 29,734 |
| Karnataka | Hampi’s boulder-strewn Tungabhadra banks | 2,354 / 1,067 | [The calm water of the Tungabhadra River at Hampi.jpg](<https://commons.wikimedia.org/wiki/File:The_calm_water_of_the_Tungabhadra_River_at_Hampi.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Mbigul | 103,109 / 27,328 |
| Keralam | Alappuzha backwaters | 3,123 / 994 | [Kerala Backwaters near Nedumudy - 4.jpg](<https://commons.wikimedia.org/wiki/File:Kerala_Backwaters_near_Nedumudy_-_4.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Ingo Mehling | 109,205 / 32,837 |
| Ladakh | Pangong Tso | 1,724 / 782 | [Pangong Tso 2.jpg](<https://commons.wikimedia.org/wiki/File:Pangong_Tso_2.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | KennyOMG | 117,770 / 34,242 |
| Lakshadweep | Agatti lagoon | 3,193 / 896 | [Lakshadweep - Agatti Islands.jpg](<https://commons.wikimedia.org/wiki/File:Lakshadweep_-_Agatti_Islands.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Asssagar | 110,581 / 28,242 |
| Maharashtra | Raigad Fort above the Sahyadri | 2,044 / 915 | [Raigad Fort-Rigad.JPG](<https://commons.wikimedia.org/wiki/File:Raigad_Fort-Rigad.JPG>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Gbaadkar | 103,927 / 31,729 |
| Meghalaya | Living root bridge at Nongriat | 2,840 / 1,104 | [Living root bridges of Nongriat village in East Khasi Hills district, Meghalaya JEG7407.jpg](<https://commons.wikimedia.org/wiki/File:Living_root_bridges_of_Nongriat_village_in_East_Khasi_Hills_district%2C_Meghalaya_JEG7407.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | PJeganathan | 99,418 / 34,317 |
| Manipur | Loktak Lake’s floating phumdis | 2,132 / 958 | [Loktak Lake Manipur 01.jpg](<https://commons.wikimedia.org/wiki/File:Loktak_Lake_Manipur_01.jpg>) | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) | ch_15march | 101,773 / 25,715 |
| Madhya Pradesh | Ujjain’s Mahakal skyline and Shipra ghats | 3,265 / 979 | [Vedh Shala, Ujjain 01.jpg](<https://commons.wikimedia.org/wiki/File:Vedh_Shala%2C_Ujjain_01.jpg>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Bernard Gagnon | 95,008 / 32,289 |
| Mizoram | Reiek’s ridgeline | 2,055 / 763 | [Reiek.JPG](<https://commons.wikimedia.org/wiki/File:Reiek.JPG>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Coolcolney | 101,516 / 25,494 |
| Nagaland | Dzükou Valley | 1,947 / 790 | [Breathtaking beauty of Dzukou Valley in Manipur-Nagaland border (edit).jpg](<https://commons.wikimedia.org/wiki/File:Breathtaking_beauty_of_Dzukou_Valley_in_Manipur-Nagaland_border_(edit).jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Original: Samudra Bikash Hazarika Derivative work: UnpetitproleX | 80,339 / 30,624 |
| Odisha | Chilika Lake | 2,687 / 932 | [Chilika Lake (77300).jpg](<https://commons.wikimedia.org/wiki/File:Chilika_Lake_(77300).jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Hellohappy | 96,935 / 35,736 |
| Punjab | Punjab wheat fields and tubewell | 3,735 / 1,007 | [Agriculture in India tractor farming Punjab preparing field for a wheat crop without burning previous crop stalk.jpg](<https://commons.wikimedia.org/wiki/File:Agriculture_in_India_tractor_farming_Punjab_preparing_field_for_a_wheat_crop_without_burning_previous_crop_stalk.jpg>) | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/) | CIAT | 113,476 / 33,823 |
| Puducherry | Puducherry’s seaside promenade | 2,147 / 938 | [Beach Promenade, Pondicherry, India.jpg](<https://commons.wikimedia.org/wiki/File:Beach_Promenade%2C_Pondicherry%2C_India.jpg>) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | Dey.sandip / Sandip Dey | 109,922 / 31,845 |
| Rajasthan | Jaisalmer Fort above the desert | 1,910 / 844 | [Jaisalmer Fort, India.jpg](<https://commons.wikimedia.org/wiki/File:Jaisalmer_Fort%2C_India.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Clément Bardot | 85,826 / 31,366 |
| Sikkim | Kanchenjunga above Sikkim’s valleys | 2,611 / 854 | [Peaks of the Kanchenjunga as seen from the West Sikkim district of Sikkim.jpg](<https://commons.wikimedia.org/wiki/File:Peaks_of_the_Kanchenjunga_as_seen_from_the_West_Sikkim_district_of_Sikkim.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Billjones94 | 97,444 / 32,407 |
| Tamil Nadu | Nilgiri tea slopes and mountain railway | 2,511 / 1,033 | [Gandhipuram Tea Estate Coonoor Nilgiris Jun25 A7CR 05879.jpg](<https://commons.wikimedia.org/wiki/File:Gandhipuram_Tea_Estate_Coonoor_Nilgiris_Jun25_A7CR_05879.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Timothy A. Gonsalves | 107,852 / 27,998 |
| Tripura | Neermahal on Rudrasagar Lake | 2,775 / 896 | [Neermahal, Tripura 9 March, 2018 02.jpg](<https://commons.wikimedia.org/wiki/File:Neermahal%2C_Tripura_9_March%2C_2018_02.jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Afifa Afrin | 114,573 / 28,600 |
| Telangana | Charminar | 3,554 / 987 | [Charminar 12032013.jpg](<https://commons.wikimedia.org/wiki/File:Charminar_12032013.jpg>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Joydeep | 107,800 / 33,256 |
| Uttarakhand | Valley of Flowers | 4,097 / 989 | [Valley of flowers national park, Uttarakhand, India 03 (edit).jpg](<https://commons.wikimedia.org/wiki/File:Valley_of_flowers_national_park%2C_Uttarakhand%2C_India_03_(edit).jpg>) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Original: Rohit Sharma Derivative work: UnpetitproleX | 114,812 / 32,101 |
| Uttar Pradesh | Fatehpur Sikri’s sandstone courtyards | 2,320 / 892 | [Panch Mahal-Fatehpur-Fatehpur Sikri India0014.JPG](<https://commons.wikimedia.org/wiki/File:Panch_Mahal-Fatehpur-Fatehpur_Sikri_India0014.JPG>) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Diego Delso | 114,478 / 35,009 |
| West Bengal | Sundarbans tidal mangroves | 3,925 / 1,075 | [Sundarban Mudflats during low tide, Sundarban Tiger Reserve, West Bengal, India 02.jpg](<https://commons.wikimedia.org/wiki/File:Sundarban_Mudflats_during_low_tide%2C_Sundarban_Tiger_Reserve%2C_West_Bengal%2C_India_02.jpg>) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Kingshuk Mondal | 117,223 / 26,522 |
