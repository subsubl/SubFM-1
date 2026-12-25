# SubSpace — Credits & Licensing

## License posture

- **SubSpace (`apps/subspace/`)**: **GPL-3.0-only** as a SubCore overlay (`firmware/subcore`, GPL-3.0-only).
- **Upstream source (`charlesvestal/fm1-amb`)**: **MPL-2.0** (Mozilla Public License 2.0). Per MPL-2.0 §3.3 (*Secondary Licenses*), MPL-2.0 code that is not explicitly declared incompatible may be combined into a larger work governed by the GNU General Public License v2 or later (including **GPL-3.0-only**).

## Verbatim & project-level lineage

| Component | Author / Project | License | Notes |
| --- | --- | --- | --- |
| **AMB-1** (`fm1-amb`) | Charles Vestal | MPL-2.0 | Source architecture, 28 parameters, 8 piece recipes, 8 mode pools, loop lengths (`13, 17, 23, 29`), Euclidean drum counts (`16, 12, 7`), panel/page layout |
| **fm1-base** & **felucca-bsp** | Charles Vestal / Leo Kuroshita (Hügelton Instruments) | MPL-2.0 | Upstream platform AMB-1 was built on |
| **SubCore** (`fm-1-subcore`) | subsubl / Felucca → SLOOP → Dinghy lineage | GPL-3.0-only | Target overlay platform in SubFM-1 |
| **Dattorro plate topology** | Jon Dattorro (*Effect Design, Part 1*, JAES 1997) | Academic paper | Reverb design inspiration (as in FoMni-1 & AMB-1) |
| **Euclidean rhythms** | Godfried Toussaint / E. Bjorklund | Algorithm | Rhythm generation |
| **Music for Airports / Discreet Music** | Brian Eno | Inspiration only | Generative tape-loop & echo-chain concept (no affiliation) |
| **Terminus font (`ter-u16n`)** | Dimitar Toshkov Zhekov / Elias Hanzer | SIL OFL 1.1 | Shipped via SubCore base |
| **Loader-screen idea** | Skiff / illuminus5 | Credit only | SubCore boot screen |

*M-VAVE and FM-1 are trademarks of their owners. SubSpace is independent community firmware and is not affiliated with M-VAVE, Brian Eno, or Hügelton Instruments.*
