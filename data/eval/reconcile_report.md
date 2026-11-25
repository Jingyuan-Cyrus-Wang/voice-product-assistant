# Catalog-to-web matching evaluation

Web listings are synthetic; catalog products are real. See data/eval/reconcile_scenarios.json.

| Listings | Precision | Recall | Accuracy | Correct matches | Correct non-matches | Wrong matches | Missed matches |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 30 | 0.95 | 1.00 | 0.97 | 18 | 11 | 1 | 0 |

| Scenario | Web listing | Expected | Predicted | Method | Outcome |
| --- | --- | --- | --- | --- | --- |
| jbl-speakers | JBL Flip 5 Portable Waterproof Speaker - Gray | B09MMWM2Y8 | B09MMWM2Y8 | model_number | true_match |
| jbl-speakers | JBL Charge 5 Portable Bluetooth Speaker | — | — | — | true_no_match |
| jbl-speakers | JBL Charge 4 Portable Bluetooth Speaker, Camo | B07TRQ9JSH | B07TRQ9JSH | model_number | true_match |
| jbl-speakers | JBL Clip 4 Ultra-Portable Waterproof Speaker | — | — | — | true_no_match |
| jbl-speakers | JBL Flip 4 Bluetooth Speaker | B099V8GPR4 | B099V8GPR4 | asin | true_match |
| philips-shavers | Philips Norelco Shaver 3800 Wet & Dry Electric Shaver | B0C2625KQX | B0C2625KQX | model_number | true_match |
| philips-shavers | Philips Norelco Shaver 2500 Rechargeable Electric Shaver | — | — | — | true_no_match |
| philips-shavers | Philips S1560/81 Shaver 2100 Wet Electric Shaver | B01859QHJU | B01859QHJU | model_number | true_match |
| philips-shavers | Remington F5 Power Series Foil Shaver | — | — | — | true_no_match |
| sony-headphones | Sony MDR-ZX110AP Wired Headphones with Microphone | B00PKTU83U | B00PKTU83U | model_number | true_match |
| sony-headphones | Sony MDR-ZX110 Stereo Headphones (White) | B07CZTCCB6 | B07CZTCCB6 | model_number | true_match |
| sony-headphones | Sony WH-1000XM5 Wireless Noise Canceling Headphones | — | — | — | true_no_match |
| cerave-skincare | CeraVe Moisturizing Cream, 16 oz Body and Face Moisturizer | B08KVK68F7 | B08KVK68F7 | brand_title | true_match |
| cerave-skincare | CeraVe Foaming Facial Cleanser for Normal to Oily Skin, 12 oz | B0B4C56R68 | B0B4C56R68 | brand_title | true_match |
| cerave-skincare | CeraVe PM Facial Moisturizing Lotion, 3 oz | — | — | — | true_no_match |
| cerave-skincare | La Roche-Posay Toleriane Hydrating Gentle Cleanser | — | — | — | true_no_match |
| earbuds | TOZO T6 True Wireless Earbuds | B08XNCHTCY | B08XNCHTCY | brand_title | true_match |
| earbuds | Anker Soundcore Life P2 True Wireless Earbuds | B08TMJFSV3 | B08TMJFSV3 | brand_title | true_match |
| earbuds | Apple AirPods Pro (2nd Generation) with USB-C Case | — | — | — | true_no_match |
| earbuds | Apple AirPods (2nd Generation) with Charging Case | B07PXGQC1Q | B07PXGQC1Q | model_number | true_match |
| earbuds | TOZO T12 Wireless Earbuds | — | — | — | true_no_match |
| amazon-devices | Amazon Echo Dot (5th Gen) Smart Speaker with Alexa | B0BF73CTQF | B0BF73CTQF | model_number | true_match |
| amazon-devices | Amazon Fire TV Stick 4K Streaming Device | B0C3NMZ2C7 | B0C3NMZ2C7 | brand_title | true_match |
| amazon-devices | Amazon Fire TV Stick Lite with Alexa Voice Remote Lite | B08F9ZCTCL | B08F9ZCTCL | brand_title | true_match |
| amazon-devices | Amazon Echo Pop Compact Smart Speaker | — | B01K8B8YA8 | brand_title | **wrong_match** |
| sandisk-cards | SanDisk Ultra 32GB microSDHC Card with Adapter | B00EKPHOY6 | B00EKPHOY6 | brand_title | true_match |
| sandisk-cards | SanDisk Extreme 256GB microSDXC UHS-I Card | B09V1FT19S | B09V1FT19S | brand_title | true_match |
| sandisk-cards | SanDisk Ultra 128GB microSDXC Card with Adapter | — | — | — | true_no_match |
| olaplex | Olaplex No. 3 Hair Perfector, 3.3 oz | B01LDFHH1K | B01LDFHH1K | model_number | true_match |
| olaplex | Olaplex No. 4 Bond Maintenance Shampoo | — | — | — | true_no_match |
