# Source packets — provenance

The experiment's documents are **carved pages** from larger public agenda/financial
packets. The carved pages live in `data/corpus/`. The full source packets were kept
in `data/source_packets/` only for re-carving; they are re-downloadable from the URLs
below, so the folder is deleted after carving to save ~450 MB. Re-fetch any with
`curl -L -A "Mozilla/5.0 (research)" -o <name>.pdf "<url>"`.

## Downloaded (public, re-fetchable)

| packet | URL |
|---|---|
| canopy | https://canopycdd.com/wp-content/uploads/2026/07/07.08.26-canopy-agenda-package.pdf |
| poinciana | https://poincianacdd.org/wp-content/uploads/2025/07/pc_071625_agenda-2.pdf |
| saddlepreserve | https://saddlepreserve.vglobaltech.com/wp-content/uploads/2025/09/scp_052725_agendapkg-1.pdf |
| vieraeast | https://vieraeastcdd.com/wp-content/uploads/2024/08/ve_082224_agenda-1.pdf |
| vieraeast26 | https://vieraeastcdd.com/wp-content/uploads/2026/07/ve_072326_agenda-1-1.pdf |
| townepark | https://towneparkcdd.com/wp-content/uploads/2025/02/tp_030425_agenda-1.pdf |
| windward | https://windwardcdd.com/wp-content/uploads/2025/10/win_101525_agenda.pdf |
| highlandmeadows | https://highlandmeadowswestcdd.com/wp-content/uploads/2024/10/hmw_101524_agenda.pdf |
| scenichighway | https://scenichighwaycdd.com/wp-content/uploads/2025/01/sh_012125_agenda-2.pdf |
| hartfordterrace | https://hartfordterracecdd.com/wp-content/uploads/2025/02/HFT_022025_agenda.pdf |
| falcontrace | https://falcontracecdd.com/wp-content/uploads/2025/03/ft_031925_agenda.pdf |
| dgfarms | campussuite-storage.s3.amazonaws.com/prod/1558785/.../DG%20Farms%20CDD%202025-11-10%20Final%20Agenda_merged.pdf |
| quarry | campussuite-storage.s3.amazonaws.com/prod/1558996/.../2025-08-11%20Agenda%20Package%20Quarry.pdf |
| fiddlerscreek | https://fiddlerscreekcdd2.net/_assets/documents/fy-2026/2025-10-22-FCCDD2-agenda.pdf |
| troutcreek | https://troutcreekcdd.vglobaltech.com/wp-content/uploads/2026/01/2026-01-22-trout-creek-cdd-final-agenda-package.pdf |
| bainebridge | https://bainebridgecdd.vglobaltech.com/wp-content/uploads/2026/04/2025-08-14-bainebridge-cdd-final-agenda-package.pdf |
| southaven | https://southavencdd.vglobaltech.com/wp-content/uploads/2026/04/2025-08-06-southaven-cdd-final-agenda-package.pdf |
| mediterra | https://mediterracdd.net/_assets/documents/fy-2025/2025-08-20-MCDD-agenda.pdf |
| heritagelanding | https://heritagelandingcdd.vglobaltech.com/wp-content/uploads/2025/12/2025-12-11-heritage-landing-cdd-final-agenda-package.pdf |
| brightshore | https://brightshorecdd.com/wp-content/uploads/2026/07/2-brightshore-cdd-public-hearings-and-meeting-agenda-5-22-23.pdf |
| clearwatercay | https://clearwatercaycdd.com/wp-content/uploads/2020/03/ccay-agenda-packet-meeting_-7-25-19-OCR.pdf |
| clearwatercay2 | https://clearwatercaycdd.com/wp-content/uploads/2020/03/ccay-agenda-packet-01.24.2019-compressed-1-OCR.pdf |
| channingpark | campussuite-storage.s3.amazonaws.com/prod/1558905/.../2026-04-16-Channing%20Park%20-%20Revised%20Final%20Agenda%20Packet.pdf |
| cedarhammock | campussuite-storage.s3.amazonaws.com/prod/1558978/.../2026-06-09%20FINAL%20AGENDA%20PACKAGE%20CH.pdf |
| summerwoods | campussuite-storage.s3.amazonaws.com/prod/1558894/.../2026-02-05-Summer%20Woods%20CDD%20-%20Final%20Agenda.pdf |
| glencreek | campussuite-storage.s3.amazonaws.com/prod/1558810/.../2025-12-17%20Villages%20of%20Glen%20Creek%20Final%20Agenda.pdf |
| capitola_ca_1 | mccmeetingspublic.blob.core.usgovcloudapi.net/capitolaca-meet-c7bfcb0707e8406d9adb1c8d56860419/ITEM-Attachment-001-14c59e59268b45ab800aaf26245ac597.pdf |
| capitola_ca_2 | mccmeetingspublic.blob.core.usgovcloudapi.net/capitolaca-meet-9aa998daabc34993bd7584d816efbcdd/ITEM-Attachment-001-b87d31206c0d49f392e1182422231aa0.pdf |
| elkgrove_ca | https://elkgrove.gov/sites/default/files/city-files/City%20Government/City%20Clerk/City%20Council%202024/Attachments/11-13-24-7-4.pdf |
| osceola_1125 | https://osceolaclerk.com/wp-content/uploads/Warrant-Disbursement-11.30.25_Redacted.pdf |
| ntoolefire_ut | https://ntfdu.specialdistrict.org/files/86e6949fa/2-September+2024+Bills%2C+Deposits+and+Payroll.pdf |
| pacificgrove_ca | https://files.cityofpacificgrove.org/Document_Center/Departments/Administrative%20Services/Annual%20Budget%20%26%20Financial%20Reports/Check%20Register%20Report%20December%202021.pdf |
| mission_tx | https://missiontexas.us/DocumentCenter/View/1514/Bank-Drafts-July-2025pdf |

Also: the four RCSD pilot registers — see `data/pilot_dl.tsv` (URL + SHA-256).

## User-supplied originals (preserved in `data/originals/`, NOT re-downloadable here)

- `04.15.26-Anabelle-Island-Agenda-Package.pdf` (Anabelle Island CDD — summary table source)
- `09-16-26-meeting-w-1.pdf` (Rivers Edge CDD — summary table source)
- `fs13-1573478246-80781.pdf` (Cheboygan County MI — degenerate source)
- `Agenda Packet 20251021 SBM.pdf` (Fallbrook CA — scanned packet, unused)
- `2019-12-10m.pdf` (township minutes — unused)
- `kinnelon_nj_2024-02_checkregister_IMAGEONLY.pdf` (Kinnelon NJ full packet — register-carve source)
