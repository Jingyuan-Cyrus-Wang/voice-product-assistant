# Retrieval evaluation

## Retrieval modes

| Mode | Min sim | Hit@1 | Hit@5 | MRR | Precision@5 | Constraint compliance | Negatives rejected |
| --- | --- | --- | --- | --- | --- | --- | --- |
| dense | 0.40 | 0.64 | 1.00 | 0.81 | 0.86 | 1.00 | 0.67 |
| sparse | 0.40 | 0.86 | 0.93 | 0.89 | 0.87 | 1.00 | 0.67 |
| hybrid | 0.40 | 0.71 | 0.93 | 0.82 | 0.90 | 1.00 | 0.67 |

## Hybrid similarity threshold sweep

| Mode | Min sim | Hit@1 | Hit@5 | MRR | Precision@5 | Constraint compliance | Negatives rejected |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hybrid | 0.00 | 0.71 | 0.93 | 0.82 | 0.91 | 1.00 | 0.00 |
| hybrid | 0.25 | 0.71 | 0.93 | 0.82 | 0.91 | 1.00 | 0.17 |
| hybrid | 0.30 | 0.71 | 0.93 | 0.82 | 0.91 | 1.00 | 0.33 |
| hybrid | 0.35 | 0.71 | 0.93 | 0.82 | 0.91 | 1.00 | 0.50 |
| hybrid | 0.40 | 0.71 | 0.93 | 0.82 | 0.90 | 1.00 | 0.67 |
| hybrid | 0.45 | 0.71 | 0.93 | 0.82 | 0.88 | 1.00 | 0.83 |

## Per-query results (hybrid, min similarity 0.40)

| Query | Type | Result | Top results |
| --- | --- | --- | --- |
| rechargeable Philips electric shaver for wet and dry shaving with a pop-up trimmer | known_item | rank 2 | Philips Norelco S1560/81 Shaver 2100 Rechargeable Wet Electr ($129.9, sim 0.6491)<br>Philips Norelco Shaver 3800, Rechargeable Wet & Dry Shaver w ($79.99, sim 0.6599)<br>Philips Norelco Shaver 2300 Rechargeable Electric Shaver wit ($44.96, sim 0.6664) |
| Avene thermal spring water face mist for sensitive skin | known_item | rank 1 | Eau Thermale Avene Thermal Spring Water, Soothing Calming Fa ($37.0, sim 0.69)<br>Aveeno Daily Moisturizing Dry Body Oil Mist with Oat and Joj ($10.45, sim 0.5391)<br>Mario Badescu Facial Spray with Aloe, Herbs and Rose Water f ($7.0, sim 0.4978) |
| extra hold shining hair gel from SoftSheen Carson | known_item | rank 2 | SoftSheen-Carson Let's Jam! Shining and Conditioning Gel by  ($8.0, sim 0.6929)<br>SoftSheen-Carson Let's Jam! Shining and Conditioning Hair Ge ($6.63, sim 0.6912)<br>Cantu Extra Hold Edge Stay Gel for Natural Hair with Shea Bu ($17.12, sim 0.5624) |
| pure acetone remover for gel nail polish | known_item | rank 1 | Pronto 100% Acetone Gel Nail Polish Remover - Gel Polish Rem ($12.99, sim 0.7218)<br>Eternal Gel Polish Remover for Nails - 100% Acetone Gel Nail ($9.75, sim 0.6868)<br>Super Nail Pure Acetone, AS SHOWN 16 Fl Oz ($13.38, sim 0.6819) |
| conditioner that neutralizes brassy tones in bleached hair | known_item | **missed** | Bold Uniq Purple Hair Mask - For Blonde, Platinum, Bleached, ($29.99, sim 0.6152)<br>Matrix Brass Off Blue Shampoo / Color Depositing / Refreshes ($40.0, sim 0.6222)<br>REDKEN Blondage Color Depositing Purple Shampoo For Blonde H ($7.0, sim 0.6124) |
| painless hair removal cream for men | known_item | rank 1 | Nad's for Men Hair Removal Cream - Painless Hair Removal For ($5.98, sim 0.6851)<br>NOBVEQ Crystal Hair Eraser,Reusable Crystal Hair Remover Mag ($8.97, sim 0.5468)<br>Veet Hair Removal Cream for Men, 13.5 Ounce ($19.97, sim 0.63) |
| grapefruit body wash with salicylic acid for body acne | known_item | rank 1 | Amazon Basics Clarifying Pink Grapefruit Body Wash, 2% Salic ($17.63, sim 0.6722)<br>Neutrogena Oil-Free Salicylic Acid Pink Grapefruit Pore Clea ($9.54, sim 0.6084)<br>Neutrogena Oil Free Acne Facial Moisturizer with.5% Salicyli ($9.12, sim 0.5595) |
| JBL Charge 4 waterproof speaker | known_item | rank 1 | JBL Charge 4 - Waterproof Portable Bluetooth Speaker - Squad ($99.95, sim 0.7851)<br>JBL CHARGE 5 - Portable Bluetooth Speaker with IP67 Waterpro ($149.95, sim 0.7201)<br>JBL Clip 4 - Portable Mini Bluetooth Speaker, big audio and  ($79.95, sim 0.6826) |
| powered 4-port USB 3.0 hub with a smart charging port | known_item | rank 2 | Powered USB Hub 3.0, Atolla 7-Port USB Data Hub Splitter wit ($26.99, sim 0.6796)<br>Powered USB Hub, atolla 4-Port USB 3.0 Hub with 4 USB 3.0 Da ($19.99, sim 0.6628)<br>USB 3.0 Hub Splitter - USB Extender 4 Port USB Ultra Slim Da ($11.99, sim 0.6357) |
| low profile tilting TV wall mount for 23 to 60 inch screens | known_item | rank 1 | PERLESMITH Tilting TV Wall Mount Bracket Low Profile for Mos ($21.99, sim 0.676)<br>BONTEC Low Profile Tilt TV Wall Mount for 23-60 inch LCD LED ($18.99, sim 0.6842)<br>Tilting TV Wall Mount Low Profile for Most 26-55" Flat Scree ($21.99, sim 0.6713) |
| KVR16LS11/4 | known_item | rank 1 | Kingston Technology KVR16LS11/4 4GB 1600MHz DDR3L PC3-12800  ($20.98, sim 0.5315)<br>Verbatim 1239475 43500 4.7GB 16x DVD+R Matt Silver - 25 Pack ($21.66, sim 0.4151)<br>Corsair Vengeance LPX 128GB (4x32GB) DDR4 3200(PC4-28800) C1 ($279.99, sim 0.4606) |
| 3 foot cat 6 ethernet patch cables, pack of five | known_item | rank 1 | Amazon Basics Snagless RJ45 Cat-6 Ethernet Patch Internet Ca ($10.68, sim 0.665)<br>Rankie RJ45 Cat6 Snagless Ethernet Patch Cable, 5-Pack, 10 F ($14.99, sim 0.7159)<br>Amazon Basics RJ45 Cat 7 High-Speed Gigabit Ethernet Patch I ($15.67, sim 0.6343) |
| Logitech G930 wireless gaming headset with 7.1 surround | known_item | rank 1 | Logitech G Wireless Gaming Headset G930 with 7.1 Surround So ($211.86, sim 0.833)<br>Logitech H390 Wired Headset for PC/Laptop, Stereo Headphones ($21.88, sim 0.5149)<br>Turtle Beach Recon 70 Multiplatform Gaming Headset for Xbox  ($39.49, sim 0.4843) |
| Roku soundbar with wireless subwoofer and built-in 4K streaming | known_item | rank 1 | Roku Streambar & Wireless Bass / 4K HDR Streaming Player & P ($259.98, sim 0.7425)<br>Roku Streaming Stick+ / HD/4K/HDR Streaming Device with Long ($54.95, sim 0.627)<br>Polk Audio Signa S3 Ultra-Slim TV Sound Bar and Wireless Sub ($299.0, sim 0.6266) |
| noise cancelling over-ear headphones | category | P@5 1.00 | INFURTURE Rose Gold Active Noise Cancelling Headphones with  ($49.99, sim 0.5941)<br>Sony Noise Cancelling Headphones WHCH710N: Wireless Bluetoot ($71.25, sim 0.6146)<br>Sony MDRZX110NC Noise Cancelling Headphones, Black, medium ($17.66, sim 0.5775) |
| wireless earbuds for running | category | P@5 1.00 | occiam Wireless Earbuds Bluetooth Headphones 48H Play Back E ($25.49, sim 0.6169)<br>Otium Bluetooth Headphones, Wireless Headphones IPX7 Waterpr ($23.91, sim 0.5818)<br>OKEEFE Bluetooth Headphones 48Hrs Playback Wireless Earbuds  ($34.99, sim 0.6157) |
| portable bluetooth speaker for the beach | category | P@5 1.00 | Altec Lansing Mini H2O - Waterproof Bluetooth Speaker, IP67  ($25.35, sim 0.6293)<br>Kunodi Outdoor Waterproof Bluetooth Speaker, Wireless Portab ($27.99, sim 0.6183)<br>EBODA Shower Bluetooth Waterproof Speaker, IPX7 Floating Por ($26.99, sim 0.5966) |
| quiet wireless computer mouse for the office | category | P@5 1.00 | VssoPlor Wireless Mouse, 2.4G Slim Portable Computer Mice wi ($13.99, sim 0.6291)<br>Wireless Bluetooth Computer Mouse for MacBook Air Mac Pro La ($19.99, sim 0.614)<br>cimetech Wireless Mouse, 2.4G Wireless Ergonomic Optical Mou ($9.99, sim 0.6214) |
| microSD card with lots of storage for a Nintendo Switch | category | P@5 1.00 | [Gigastone] Micro SD Card 32GB, Gaming Plus, MicroSDHC Memor ($9.98, sim 0.6169)<br>Micro Center Premium 64GB microSDXC Card, Nintendo-Switch Co ($6.49, sim 0.6745)<br>Silicon Power 256GB Micro SD Card U3 Nintendo-Switch Compati ($14.99, sim 0.633) |
| fast external SSD for backing up photos | category | P@5 0.80 | SanDisk 1TB Extreme Portable External SSD - Up to 550MB/s -  ($106.88, sim 0.5625)<br>SAMSUNG T7 Portable SSD 500GB - Up to 1050MB/s - USB 3.2 Ext ($69.99, sim 0.5378)<br>Crucial X8 2TB Portable SSD - Up to 1050MB/s - PC and Mac -  ($114.99, sim 0.5691) |
| smartwatch for fitness tracking | category | P@5 1.00 | Smart Watch for Men Women, 2022 Fitness Tracker 1.69" Touch  ($32.99, sim 0.6749)<br>Fitpolo Smart Watch for Android and iOS Phones IP68 Swimming ($39.99, sim 0.6594)<br>Motast Smart Watch 2022 Watches for Women, Fitness Tracker 1 ($39.99, sim 0.6551) |
| wifi router for a large house | category | P@5 0.20 | WiFi Extender Signal Booster for Home, Wireless Internet Rep ($45.99, sim 0.5045)<br>Tenda Mesh WiFi System (MW6) - Up to 4000 Sq.Ft. Coverage, 2 ($77.99, sim 0.4989)<br>Google WiFi system, 3-Pack - Router Replacement for Whole Ho ($156.01, sim 0.5269) |
| HDMI cable for a 4K TV | category | P@5 1.00 | 4K HDR HDMI Cable 10 Feet, 18Gbps 4K 120Hz, 4K 60Hz(4:4:4 HD ($12.99, sim 0.7074)<br>PowerBear 4K HDMI Cable 0.5 ft / High Speed, Braided Nylon & ($7.99, sim 0.6758)<br>Fosmon 4K HDMI Cable 10 FT, Gold-Plated Ultra High Speed [10 ($5.99, sim 0.6785) |
| shampoo for dandruff and itchy scalp | category | P@5 1.00 | Degrease Shampoo for Oily Hair Care - Clarifying Shampoo for ($21.95, sim 0.5736)<br>Sage and Rosemary Shampoo Sulfate Free - Ultra Clarifying Sh ($23.95, sim 0.5788)<br>Selsun Blue Medicated Anti-dandruff Shampoo with Menthol, 11 ($7.48, sim 0.5174) |
| moisturizer for dry sensitive skin | category | P@5 1.00 | CeraVe Moisturizing Cream / Body and Face Moisturizer for Dr ($17.78, sim 0.5394)<br>Vanicream Daily Facial Moisturizer With Ceramides and Hyalur ($13.99, sim 0.6229)<br>Aveeno Daily Moisturizing Dry Body Oil Mist with Oat and Joj ($10.45, sim 0.5456) |
| vitamin C serum for brightening dark spots | category | P@5 1.00 | Vitamin C Face Serum - Hyaluronic Acid, Retinol, & Vit E - A ($11.99, sim 0.5737)<br>Tree of Life Vitamin C Serum for Face - 1 Fl Oz Skin Care Se ($15.49, sim 0.5703)<br>Eva Naturals Vitamin C Serum Plus Hyaluronic Acid Serum, Ret ($25.99, sim 0.5486) |
| waterproof eyeliner that does not smudge | category | P@5 1.00 | Maybelline Eyestudio Master Precise All Day Waterproof Liqui ($6.37, sim 0.6449)<br>Maybelline New York Unstoppable Waterproof Mechanical Brown  ($6.48, sim 0.6291)<br>Pencil Eyeliner by Revlon, ColorStay Eye Makeup with Built-i ($5.27, sim 0.6149) |
| hair dryer that reduces frizz | category | P@5 0.80 | Revlon 1875W Compact Folding Handle Hair Dryer / Great for T ($15.19, sim 0.5599)<br>Revlon Infrared Hair Dryer / 1875 Watts of Maximum Shine, So ($26.44, sim 0.5533)<br>Diffuser Hair Dryer, 2200 Watt Professional Ionic Salon Blow ($89.97, sim 0.5805) |
| SPF 50 sunscreen for the face | category | P@5 1.00 | 2 LOT X Neutrogena Ultrasheer Dry-touch Sunblock SPF 50+ - ( ($14.0, sim 0.5713)<br>Hawaiian Tropic Weightless Hydration Lotion Sunscreen for Fa ($8.24, sim 0.5465)<br>Australian Gold Botanical SPF 50 Tinted Sunscreen for Face,  ($16.0, sim 0.5406) |
| long-lasting red lipstick | category | P@5 1.00 | Maybelline New York Super Stay 24, 2-Step Liquid Lipstick Ma ($8.5, sim 0.654)<br>Liquid Lipstick with Clear Lip Gloss by Revlon, ColorStay Ov ($6.21, sim 0.6459)<br>evpct 20 Colors Liquid Matte Lipstick Set Lip Stick Stain Pa ($9.99, sim 0.592) |
| beard trimmer for men | category | P@5 0.60 | Ceenwes Beard Trimmer for Men, IPX7 Waterproof Electric Hair ($22.09, sim 0.6362)<br>Panasonic Multi-Groomer Men’s Trimmer for Beard, Hair and Bo ($75.99, sim 0.6103)<br>PHILIPS GoStyler, Trim and Shape Multi-Groom Ultra Precise B ($28.0, sim 0.6212) |
| bluetooth speaker | category | P@5 1.00 | JBL GO2 Portable Bluetooth Speaker with Rechargeable Battery ($34.99, sim 0.5899)<br>JBL GO2 - Waterproof Ultra Portable Bluetooth Speaker - Red ($22.88, sim 0.5299)<br>JBL FLIP 5, Waterproof Portable Bluetooth Speaker, Gray ($89.95, sim 0.5136) |
| face moisturizer | category | P@5 0.60 | CeraVe Moisturizing Cream / Body and Face Moisturizer for Dr ($17.78, sim 0.5257)<br>CeraVe Moisturizing Lotion SPF 30/ Sunscreen and Face Moistu ($13.98, sim 0.557)<br>CeraVe PM Facial Moisturizing Lotion / Night Cream with Hyal ($14.91, sim 0.5553) |
| skincare in recyclable or refillable packaging | category | P@5 0.60 | simplehuman Moisturizing Liquid Hand Soap Refill Pouch, 34 F ($9.0, sim 0.4561)<br>Face Roller by Revlon, Reusable Facial Skincare Tool & Refil ($26.76, sim 0.4396)<br>Neutrogena Cleansing Fragrance Free Makeup Remover Face Wipe ($10.27, sim 0.4041) |
| wireless earbuds | category | P@5 1.00 | Wireless Earbuds, HSPRO Bluetooth Earbuds Touch Control in-E ($9.75, sim 0.5384)<br>Amazon Basics In-Ear Wired Headphones, Earbuds with Micropho ($6.89, sim 0.5357)<br>SAMSUNG (2 Pack) OEM Wired 3.5mm White Headset with Micropho ($12.0, sim 0.5063) |
| headphones | category | P@5 1.00 | Artix CL750 Wired Headphones with Mic & Volume Control — Noi ($26.99, sim 0.5089)<br>Behringer HPX2000 Headphones High-Definition DJ Headphones B ($25.0, sim 0.5389)<br>Sony MDR-E9LPB Headphone ($12.25, sim 0.4992) |
| gas-powered lawn mower | negative | rejected | (none) |
| dry dog food for puppies | negative | **returned 1** | The Blissful Dog Bernese Mountain Nose Butter – Dog Nose But ($12.0, sim 0.4029) |
| all-season car tires | negative | rejected | (none) |
| stainless steel kitchen knife set | negative | **returned 5** | Nail Clippers Sets High Precisio Stainless Steel Nail Cutter ($14.99, sim 0.4271)<br>Tweezerman Stainless Steel Nail Combo Set with Fingernail an ($9.93, sim 0.4364)<br>Yougai Manicure Set Nail Clippers Pedicure Kit -18 Pieces St ($9.88, sim 0.4627) |
| men's running shoes size 10 | negative | rejected | (none) |
| what's the weather tomorrow | negative | rejected | (none) |
| wireless earbuds with noise cancelling | category | P@5 1.00 | Soundcore by Anker Life A2 NC Multi-Mode Noise Cancelling Wi ($54.99, sim 0.5753)<br>JBL Tune 230NC TWS True Wireless In-Ear Noise Cancelling Hea ($99.95, sim 0.5792)<br>TOZO NC2 Hybrid Active Noise Cancelling Wireless Earbuds, in ($33.98, sim 0.6279) |
| wired earbuds with a microphone | category | P@5 1.00 | LUDOS Clamor Wired Earbuds in Ear, Noise Isolating Headphone ($19.97, sim 0.566)<br>Symphonized Wired Earbuds with Microphone - Noise Isolating  ($29.99, sim 0.5058)<br>Panasonic ErgoFit Wired Earbuds, In-Ear Headphones with Micr ($13.99, sim 0.5225) |
