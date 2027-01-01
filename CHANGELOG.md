# Changelog

All notable changes to SwissRef are listed here. Versions follow [Semantic Versioning](https://semver.org); the backend writes pre-releases in the form of [PEP 440](https://peps.python.org/pep-0440/) (`0.2.0a1` for `0.2.0-alpha.1`).

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.2.0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v1.1.0...v1.2.0) (2027-01-01)

### Added

* add a ranking list of the referees ([#322](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/322)) ([1c9f1c0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/1c9f1c0cfe094b21acf987e0935963e22e33d091))
* add a read-only viewer role for each competition category ([#319](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/319)) ([05c169e](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/05c169e00f90643b0356a91953e238a8ef39fb4f))
* add contest feedback API and the JudoManager ID of referees ([#317](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/317)) ([f8314a2](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/f8314a27775811e52da8278712e295b7d3b8d550))
* give contest feedback from the phone ([#318](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/318)) ([756573d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/756573d5b53b7a72f648887e634b70a3841cfff7))
* read and edit contest feedback ([#320](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/320)) ([76e226a](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/76e226a84b88122b09f328742aa122886285558f))

### Fixed

* choose among many referees and align the rating names ([#326](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/326)) ([f5e448e](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/f5e448e55d79eaf1da1b6ad4ec73f7d2e2e20a0d))
* describe feedback, ranking and viewers in the privacy notice ([#329](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/329)) ([67ee86f](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/67ee86fa199cd3937b3903d267b61f77a052432b))
* fit many events into the ranking by event ([#327](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/327)) ([b333c51](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b333c513c713c8bb23e23b574d60af6a66ec4ed7))
* rank only referees who attended an event ([#323](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/323)) ([f3d853b](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/f3d853be9a444501fd25eaa82262c1010098e7ce))
* require attendance for a grade entered with an exam at an event ([#324](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/324)) ([839e5fb](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/839e5fb9e74dc20fbf65aff62decb4e131a344f9))
* restore the attendance and contest feedback pages ([#325](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/325)) ([401422a](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/401422aea077575d6d572a91475c6fa9b14a9d6b))
* show contest feedback with the event's grade on the grades page ([#328](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/328)) ([8fbf29b](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/8fbf29b989d26497ac35b66a85494332ff8f3584))

## [1.1.0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v1.0.1...v1.1.0) (2026-12-31)

### ⚠ BREAKING CHANGES

* **backend:** the API no longer offers GET events/, POST competition/,
  competition/<id>/, competition/<id>/applications/, applications/<id>/,
  applications/<id>/manage/, profiles/<id>/, locations/<id>/, licenses/<id>/
  and POST licenses/.

  * refactor(backend): keep the public profile endpoint

  profiles/<id>/ is needed for a coming view to edit any user. The smoke test
  of the production stack asks an endpoint that still exists.

### Added

* add an imprint and privacy page with the operator's details set per deployment ([#271](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/271)) ([16a9ec9](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/16a9ec9eb13f5725cb43c071154c406d0d30acdd))
* add the shop catalogue screens ([#289](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/289)) ([c5b3640](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/c5b36400176dc9c90e3da2d15c9bb46a83802873))
* **backend:** add the shop catalogue ([#287](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/287)) ([0ac6c4d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/0ac6c4dd7b0825dc06b807440d8637c3cf0d8638))
* collect shop orders at events and export packing lists ([#294](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/294)) ([40ce3fb](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/40ce3fb6589991f1d0baf9efb387e1bc9def526d))
* filter the shop stock in pages and change several sizes at once ([#296](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/296)) ([7d44ebc](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/7d44ebc2473e2a1041a4c38c1aa8877b984cf650))
* give the shop its own operator and the packing list the SBEO design ([#297](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/297)) ([71a6123](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/71a612376bf28938786390e97a020d216a03b091))
* keep stock of the shop's items ([#290](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/290)) ([0939b64](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/0939b64dabed5b4b1eec65c7197e03ceca5aca77))
* mark shop items out of stock and update availability on bookings ([#295](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/295)) ([1c52fc1](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/1c52fc1f2848fb5c069a381379b72f61e0424e2f))
* order items of the shop ([#292](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/292)) ([7ae58ed](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/7ae58edf81882c47c01d700255778f69c16460ba))
* process orders of the shop ([#293](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/293)) ([1db2af9](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/1db2af916d6915ccc853802238713bbb1ced3e57))
* **shop:** connect invoicing to Cycle Invoice ([#310](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/310)) ([064e1ee](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/064e1eef782de06f4536a5f37456501eeaf8721d))
* **shop:** open the shop to every user and announce new orders ([#301](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/301)) ([d77e55c](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d77e55c8c52cbe00803b640c56a5d2f870ac0d90))
* **shop:** record what is to be invoiced and export it ([#299](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/299)) ([0c0b56d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/0c0b56d9cae6169f246c6504191488e6f2f45f54))

### Fixed

* **backend:** freshen up the look of the expense form PDF ([#298](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/298)) ([918e600](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/918e600cc959847cc53b193285b0441613a5737b))
* **backend:** print letters such as Ł and ć on the expense form ([#300](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/300)) ([54813c0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/54813c059ef7cceecdf97abca610f877ce15d661))
* **deploy:** have browsers revalidate index.html and the service worker ([#284](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/284)) ([8c03105](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/8c03105d5d37a54d30da44d6006715a5c9a9c064))
* drop the fixed version tag from the frontend dev image ([#311](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/311)) ([a7d78e5](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/a7d78e578b545b8f885d25e7cb70eba184d3494f))
* **frontend:** forget loaded data when another user takes over ([#285](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/285)) ([e36f590](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/e36f59012a160734849fea77361a6a77a90a970f))
* **frontend:** refresh what a save changes and show it at once ([#286](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/286)) ([12d1426](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/12d14266997d52440242e70e45b533f0d938fd43))
* **frontend:** show all date fields in the language's format ([#291](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/291)) ([19246fe](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/19246fe0768809fecb3a6e9aaf3371a641def685))
* refuse to confirm a referee's change once the amounts have changed ([#309](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/309)) ([6d6b5e5](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/6d6b5e5e4549ccacf4e212d8c6c64bf39f9c3b94))
* refuse to confirm expenses whose amounts have changed ([#302](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/302)) ([cdda04c](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/cdda04c41e6ae624d3ff94e7defb3768a2c86905))
* remove the calendar link when an account is deleted ([#303](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/303)) ([44735f2](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/44735f21dfff2f94b361f8eb3aa65df68a345907))
* rename the Commission group to System Administrators ([#315](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/315)) ([70ffb03](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/70ffb03ac5103523107d0dd1323f371ea85b1d99))
* **shop:** choose the pick-up event from a dropdown ([#313](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/313)) ([33cb17c](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/33cb17cea2fc6a2b0634bdf376d17cedc63f45c4))
* **shop:** say nothing of VAT for prices without it ([#314](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/314)) ([73ccf27](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/73ccf27dde2773b764fbdd8ca97c73c73cb39608))

### Changed

* **backend:** check each permission once ([#272](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/272)) ([511c420](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/511c420faced0b0dfaff9a7acb70bb4a48c65dc1))
* **backend:** combine overlapping serializers ([#280](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/280)) ([d99b5cc](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d99b5cc21ae46cfc60ce315e6952211804f0407a))
* **backend:** load the assignment grid's picks in one go when saving ([#275](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/275)) ([3488fef](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/3488fefe92e6f80e63ab45a6358ead681bd8adb4))
* **backend:** remove API endpoints the app does not call ([#273](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/273)) ([56d6b64](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/56d6b643d3f0dc60b87b283b268282e27fa84231))
* **deploy:** run three Gunicorn workers by default ([#283](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/283)) ([35c818f](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/35c818f6dcfd5a2fdf3ca57d772a9edb30f0361a))
* **frontend:** share the load error, error summary, search field and restricted page ([#274](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/274)) ([29f9a47](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/29f9a4728c9b5fcccb84e4f3d26c61ef16ff77d5))

### Dependencies

* **deps-dev:** bump minimatch from 11.0.12 to 11.0.31 in /frontend ([#288](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/288)) ([b90b8fc](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b90b8fc0d5f3cbfd119f33d21bdd550de816d27a))
* **deps-dev:** leave npm out of the release tooling ([#282](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/282)) ([497c653](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/497c6538d3c8d407eae44e862a1ca7778c7b0e29))
* **deps:** bump altcha in /frontend in the minor-and-patch group ([#270](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/270)) ([c69d791](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/c69d7911cf64f90b01f3e9666165e272f9a6852d))
* **deps:** bump postgres from 19 to 19 ([#277](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/277)) ([73de047](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/73de0475202f64bb0913f0d722860226ddf3a02b))
* **deps:** bump the minor-and-patch group in /backend with 2 updates ([#278](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/278)) ([2a21392](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/2a21392887b57c74ca46c735174c185c6695751e))
* **deps:** bump the minor-and-patch group in /frontend with 10 updates ([#279](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/279)) ([928904d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/928904d0e5b83298d388d578c29d25a4a17b0709))
* **deps:** bump valkey/valkey from 9.2.2-alpine to 9.2.2-alpine ([#276](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/276)) ([a21adcc](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/a21adcc2d487f55969adbfed407bb90addd376d0))

## [1.0.1](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v1.0.0...v1.0.1) (2026-12-23)

### Fixed

* **deploy:** let the CSP allow the workers of the ALTCHA widget ([#258](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/258)) ([7ca98af](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/7ca98afc75caf9156a09a11789cb90a775e48b24))
* **frontend:** translate chief referee as Hauptkampfrichter in German ([#261](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/261)) ([8f245ea](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/8f245ea605b1a1b090e0395c95a1086e9c0a7fe7))
* **frontend:** use arbitre en chef for head referee in French ([#268](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/268)) ([3f4953d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/3f4953de45b33d3955b3eb636ff236b69b3f0e88))

## 1.0.0 (2026-12-19)

### Added

* add a calendar feed for each referee ([#138](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/138)) ([169df21](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/169df213dc1f490fd3ebcde71754b3162812c43d)), references [#38](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/38)
* add a form to send e-mails to users and addresses ([#235](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/235)) ([9261699](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/9261699db92319dac83d1989077dc87799f46b8e))
* add a permission to apply for competitions ([#237](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/237)) ([d6388ee](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d6388ee829e48ba0c3dcb3d74cfbc30f7f8c29a9))
* add accommodation requests to applications ([#139](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/139)) ([d0d928e](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d0d928e61bd70e2afd6e188b556d893606161e2a))
* add an error log for staff members ([#236](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/236)) ([c812cd6](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/c812cd6c38ae1257b6fe258d7ff06d9f4316a3da))
* add event statuses, event search and automatic archiving ([#87](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/87)) ([33e10a0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/33e10a077d630754081afdbfc1e9160ddf15ccc5))
* add push and e-mail notifications and make the app installable ([#88](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/88)) ([b3b4c98](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b3b4c98ddbacf7e5d07e460377cdcf8270d99bd0)), references [#91](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/91)
* add the SwissRef logo, brand colours and HTML e-mails ([#71](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/71)) ([db8d336](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/db8d336cc298fce4daa25594581d56fde6c8642a))
* assign groups to users from the user list ([#102](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/102)) ([b9eaed8](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b9eaed83cd2898011679772b5d73f7ecaab8d87c))
* **backend:** add the audit log foundation ([#159](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/159)) ([b5750f9](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b5750f9ae4d5b5e1f2aba43678c6953c8600b086))
* **backend:** endpoints to assign referees to several competitions ([#175](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/175)) ([d5b0680](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d5b0680a1e48b8bc86edfcc8021c6a6527cf3c7c))
* **backend:** hide accounts from the lists of users and referees ([#100](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/100)) ([1b736c6](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/1b736c6d524558940dc779d131e35ef05c97b726))
* **backend:** log changes to applications ([#165](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/165)) ([d818a5e](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d818a5e17df3ab859da1a81260d97ab22e3d1c66)), references [#141](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/141)
* **backend:** log changes to events and competitions ([#161](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/161)) ([6267342](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/62673425433b04f30bab346a301526714671188f))
* **backend:** log changes to grades and examinations ([#163](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/163)) ([4dcf66a](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/4dcf66acef60927ac991934fd57609a6951698da)), references [#146](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/146) [#141](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/141)
* **backend:** log changes to invitations and accommodation requests ([#164](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/164)) ([dfeac2a](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/dfeac2a7e3ec9f3bb992e0f65624d827b047fce3))
* **backend:** log changes to locations and addresses ([#162](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/162)) ([33f5e36](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/33f5e36db4825f1ea728413b506aa7478b1950ce))
* **backend:** log changes to users, referees and accounts ([#160](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/160)) ([430ea37](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/430ea37e1553ac82aeef0abc972f02db24e38550))
* **backend:** prune deleted events, grades and exams after a year ([#112](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/112)) ([ae709f1](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/ae709f14a6ca4834d43002d6d6df6781d111a366))
* **backend:** restore deleted events in the Django admin ([#109](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/109)) ([42c3f27](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/42c3f2731e4a2c99266db5c64ca2531ea63e2ad1))
* **backend:** retry failed mail and push, build calendar feeds in the background, index start times ([#234](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/234)) ([0977080](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/097708054b2d9107b5af3216ee7ebd3f6ddbd21b))
* **backend:** send allauth's e-mails in the background ([#140](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/140)) ([4b896d3](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/4b896d384fb3a914de87f3a2159c45d7dcd58358))
* **backend:** style the admin sign-in like the app ([#182](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/182)) ([8f15ead](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/8f15ead85e6b8440e654a597711bf795dcd0863e))
* deactivate, soft delete and anonymise user accounts ([#105](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/105)) ([d6af53a](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d6af53a0e5fd3906f697f1787dc3f789b01a1eba))
* download the expense form of an event as PDF or XLSX ([#154](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/154)) ([946d9a0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/946d9a0ba76a1b9bedd5ed6713b0bfa3093c9efe))
* enter, confirm and print the expenses of an event ([#209](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/209)) ([b4b88eb](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b4b88eb9d42d8dee719ba5052f8745c58cd29ef4))
* filter the competitions of the assignment page by category ([#181](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/181)) ([6d540a5](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/6d540a50aed4c5916ca842ed29d99bb448a1e897))
* filter the exams list in the browser and page it by 50 ([#206](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/206)) ([7787f20](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/7787f20cd2b2df9f9459f5d9f9031c93337113ed)), closes [#198](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/198)
* filter the grades in the browser and load them in pages of 100 ([#205](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/205)) ([f8b8e9e](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/f8b8e9ee9761ec6e3838d7b28cae029b90e01d9c)), closes [#196](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/196)
* **frontend:** add a back button to the event page ([#214](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/214)) ([061ee78](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/061ee785b952b6770539f4a2ba390b2b61a32841))
* **frontend:** clean up the profile page and make the security cards collapsible ([#137](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/137)) ([00ba5c1](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/00ba5c10689a038e0af7df27407ce8e278328ad6)), closes [#135](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/135), references [#135](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/135)
* **frontend:** fold the user list's details and actions on smaller screens ([#130](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/130)) ([00110d5](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/00110d576fb89d54542213df3986815be795129a))
* **frontend:** list the notifications as ticked items in the profile ([#156](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/156)) ([fe9b565](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/fe9b5655e7efacc508cb1cb692849b71be6189e8))
* **frontend:** move grades and exams to a searchable history page ([#103](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/103)) ([cb31b35](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/cb31b35ea47b0acf00cf0898d2420dc98a0c592e))
* **frontend:** say that grades and exams go with a deleted account ([#111](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/111)) ([23f4fc1](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/23f4fc10718e2139ccc06fd9f93e66e2833bc6f5))
* **frontend:** search the referees and users to add to an invitation ([#101](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/101)) ([9a83ffc](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/9a83ffcac95e2f76a71190818886d8cd9472a297))
* **frontend:** show grades compactly and edit their notes in a modal ([#125](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/125)) ([8e9464c](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/8e9464c6acc928a7047f958490779994351220d9))
* **frontend:** show the linked grade in the exam details ([#126](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/126)) ([66aa6fb](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/66aa6fb86b2c16490b1095aa465d9a54282abd39))
* **frontend:** show upcoming events as full-width cards ([#213](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/213)) ([652863d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/652863da2abe7e445ba35374bdcedfabf9096584))
* **frontend:** stack the login fields and show all actions as buttons ([#210](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/210)) ([9466930](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/94669300396dc6e85fd4dd5229cdcda3efcd55ff))
* grant the commission its rights by a group instead of the staff flag ([#238](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/238)) ([de9cbc7](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/de9cbc79463cd4520575b54092c5bcc8b5dbba14))
* grid to assign referees to several competitions at once ([#176](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/176)) ([2ddc332](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/2ddc332e0cc5b60101f848dff949160e26c12832))
* inspect and manage the background worker ([#168](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/168)) ([cbf0372](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/cbf037217167a4d9117fc0d059f973f3e98950ec)), closes [#142](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/142)
* keep the refresh token in an HttpOnly cookie ([#113](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/113)) ([59f82fa](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/59f82fae1f530e4c7a87e3bc0528b1073acfcedd))
* let observers grade and align permissions with the role rules ([#123](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/123)) ([5d0bbab](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/5d0bbabbe4e61ca5570d90d643e377d09e101926))
* list all grades under the Admin menu ([#172](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/172)) ([4b5fa61](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/4b5fa611df67b3392995c6b030aab9b7faf34831))
* list the logged-in devices and log them out ([#114](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/114)) ([6a85a84](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/6a85a84d8ac2c049c349f6dd58a7532ca7c27750))
* list, record and inspect exams under an Admin menu ([#170](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/170)) ([ad34057](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/ad340572493277b508808408851cfb05a5e88e26))
* make grades and exams read-only four weeks after they were recorded ([#110](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/110)) ([f3b4efb](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/f3b4efb1097743e5060c5d2504dd86b60507f881))
* overview of the invitations after assigning referees ([#177](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/177)) ([151af75](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/151af7593761b7c51c92a8db2a0e5f148e2feacb)), references [#14](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/14)
* search the event and examiner in the exam form ([#207](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/207)) ([8da463f](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/8da463f29de9e503f40a5b07c7181194cea6a0b9))
* show a dashboard as the start page after login ([#115](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/115)) ([dcdc1f1](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/dcdc1f1e25f4fad160042da5dda4af74495695c7))
* show licenses in the invitation view and sort and filter the referees ([#157](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/157)) ([81f169e](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/81f169e8dcedb3cab5efd3adeca85129d1878ea1)), closes [#128](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/128)
* show the change log to staff members ([#166](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/166)) ([8c79fa5](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/8c79fa523262ec71c8120f0f14498181e4fab4c2)), closes [#141](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/141), references [#141](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/141)
* show why applying is not possible, apply again after withdrawing, list only events to apply for ([#241](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/241)) ([589b3f0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/589b3f0479e2a0b7b646218341a2e7b0db47b025))
* soft delete single grades and exams ([#108](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/108)) ([9d268d7](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/9d268d72c6d9e182218a43bbc87d23e7ca47b224))
* split the grade API into own, admin and public endpoints ([#173](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/173)) ([80d4b1c](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/80d4b1c93e85ac68ee927e44c3284a56db734fc3))
* take the access to the audit log, error log and job pages from the commission group instead of the staff flag ([#240](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/240)) ([5cd829f](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/5cd829fe327b3cabc213929dff3ab4e319c11fa6))
* take the permissions to manage users from the commission group instead of the staff flag ([#239](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/239)) ([48ef867](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/48ef867486d44750a5d78ea0276dcf4bf162113b))
* travel groups in invitations ([#174](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/174)) ([d013d42](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d013d42430420c6d31be1aed5279a1a5b73384ba))
* warn about referees with overlapping appointments when inviting ([#148](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/148)) ([a552d19](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/a552d199a923605561ed4328a51ec88bb3768139))

### Fixed

* **accounts:** answer password reset requests alike for unknown addresses ([#249](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/249)) ([a604c86](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/a604c863626384915ef909e501a3b8fdcfb853c0))
* **accounts:** end the login when a used refresh token comes back ([#255](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/255)) ([595fcb0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/595fcb00a1c9e379f2dd4a05f1921caa3dd9e982))
* **api:** answer 405 for other methods on the expenses confirmation ([#251](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/251)) ([6d683e6](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/6d683e661b9f780c5ffa8d6efff702e9fbc19168))
* **api:** refuse applications for another referee before validating ([#252](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/252)) ([df07c72](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/df07c728c59aa6351d71d009c1df3d975fb792b6))
* **audit:** log real changes only, in the task's transaction, with fewer queries ([#232](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/232)) ([ee3f4fc](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/ee3f4fc11f63b674ed1d263ec6352d4d833dcd61))
* **backend:** answer the calendar feed errors in plain text ([#188](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/188)) ([30396f3](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/30396f3147a9c3b0168b980a293a472fbc31f714))
* **backend:** hide applications of deleted events ([#90](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/90)) ([b9bd4d9](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b9bd4d90dd12fe7740b86efe5c269cff17398411)), closes [#89](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/89)
* **backend:** keep the capitals in the audit log labels ([#185](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/185)) ([95c547b](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/95c547b573afa6c501b32f1571d3e49db3559449))
* **backend:** make house number, postal code and country optional ([#91](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/91)) ([169eea9](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/169eea915610d1d65ea3da98d5f3740a811f3004))
* **backend:** require the second factor on every login path ([#98](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/98)) ([dbec1c4](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/dbec1c4606bed8746555df069ac8e134bb8ac529))
* **backend:** return plain JSON errors from the API ([#189](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/189)) ([6fa3f59](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/6fa3f59520a42d5761e0d150013cb94425f6c11c))
* **backend:** shorten the lifetime of the links in e-mails ([#99](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/99)) ([a4209bc](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/a4209bc67f70013430944920de604a8f47288ca1))
* **backend:** space the buttons on the admin sign-in pages ([#183](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/183)) ([79c6e26](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/79c6e2672f7784db9979f4bdeddbc00322993656))
* **ci:** retry starting the production stack on a port binding error ([#228](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/228)) ([eba2a77](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/eba2a777cde33c28056728e8cd825b77cf470993)), references [#219](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/219)
* **deploy:** send HSTS, a report-only CSP and Permissions-Policy for the frontend ([#256](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/256)) ([511a964](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/511a964fe6f2f621fe48a430511d566f0c3c4bd1))
* **docker:** turn off Gunicorn's control socket on the read-only file system ([#231](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/231)) ([154cdee](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/154cdee2b60b35d63de883b0251d013df0a614a8))
* drop the role column from the expense form, date first in its file name ([#169](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/169)) ([a426135](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/a426135c891d4a6f8ca6481980c45f85b846f113))
* **exports:** do not turn text of users into formulas in CSV and XLSX ([#250](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/250)) ([eef57b9](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/eef57b9c2f0db98e94bffea711f01b63eb3d18fa))
* **frontend:** bigger checkboxes and switches, and a skip link back to the menu ([#227](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/227)) ([a4a8283](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/a4a8283b685b34e216365a3d97e3f36fe82e253b))
* **frontend:** do not retry requests the server refused ([#220](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/220)) ([09852d8](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/09852d8c91cc5526debbd3daede3b0ebaa5c54a6))
* **frontend:** give every page a title, with the name of the event or exam ([#225](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/225)) ([c0a26ac](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/c0a26acb104f7ab0b5eecc1de54e918c85798fd3))
* **frontend:** grey Deaktivieren button and one rule for save labels ([#229](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/229)) ([0e1a885](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/0e1a885159ff9b6ae538c3adf6872d45d980c4d1))
* **frontend:** limit the width of the login card ([#211](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/211)) ([9aff2dc](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/9aff2dcc1da08c4ae04f4b6095ca298a644e0419))
* **frontend:** make outlined buttons readable in dark mode ([#222](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/222)) ([0aeb53f](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/0aeb53f2d9e720692cd9639d3c8caeff3d2ea21e))
* **frontend:** move the my-events toggle above the search on the upcoming events page ([#244](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/244)) ([ad9dede](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/ad9dede7809b7c8b3a162de4fd212eff24f2d6c1))
* **frontend:** reload server texts when the language changes ([#94](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/94)) ([21915f8](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/21915f81afd997f8f2eb27351f954907cd257906))
* **frontend:** send head referees who may not grade back to the attendance ([#202](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/202)) ([d153f19](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/d153f190431441d863f5eabeb8213b5773f8e25b)), closes [#191](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/191)
* **frontend:** show the attendance and invitation tables as cards on phones ([#230](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/230)) ([c2bc9c2](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/c2bc9c26148bd46b029b7093d5205cd0424fc5dc))
* **frontend:** stop the interface flickering when the language is switched ([#221](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/221)) ([0c37de0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/0c37de0c76b9d4e47476d26d65e9c685d095e95e))
* **frontend:** translate and tell apart the names of some buttons ([#226](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/226)) ([2d94656](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/2d9465694a2b941913d6fb81ed1fd4d50fd9d58c))
* **frontend:** use one listbox pattern for the multi-select menu ([#96](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/96)) ([85ed84f](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/85ed84f4817ec27f26d9b2b01f93ba0c973e8701))
* offer the observer role only to referees in an observer group ([#124](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/124)) ([83e2412](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/83e2412f7a65cf0560cf9b530136320c9cd23a3d))
* place the back button on its own row above the heading on every page ([#242](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/242)) ([f59681d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/f59681d8db5c0fe3a18fac91ad285ddcb444bf55))
* **push:** only send to the hosts of known push services ([#254](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/254)) ([42807f5](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/42807f5e25090b098bc9836e067ca75f77f9189c))
* say "zurückziehen" for withdrawing an application and drop slash forms in German ([#224](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/224)) ([b833994](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b833994b1d3bd86280aa4a694a47934c08f9c17e))
* **settings:** allow no CORS origins by default ([#253](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/253)) ([4bac0ee](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/4bac0ee06dc953f461a11c58593a68998764c8d6))

### Changed

* **backend:** annotate permissions instead of a query per row ([#95](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/95)) ([b86198b](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/b86198b7027242bfa4883dbcae2fd95afbbdb1e2))
* **backend:** build push notifications in the background ([#212](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/212)) ([97d11e0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/97d11e0adf8f3858b9adb6d42775e51888fb75fb))
* **backend:** cut the queries of the competition attendance ([#204](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/204)) ([cc41c5d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/cc41c5d7ae5f1cb59ba46c162c80e464e31cfee5)), closes [#192](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/192)
* **backend:** cut the queries of the expense form download ([#201](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/201)) ([49b4de4](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/49b4de4cc48d2b44ac4bcc6fe928a096140e859f)), closes [#195](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/195)
* **backend:** cut the queries of the user profile endpoint ([#203](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/203)) ([9e55f82](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/9e55f8234a36b48751d2577663655ed9f9925d5d))
* **backend:** load the event detail in a few queries ([#200](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/200)) ([022bfab](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/022bfab483c1b20b88413667c5b882316a390d3a)), closes [#194](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/194)
* **backend:** mark an invitation sent in a constant number of queries ([#187](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/187)) ([4bbb088](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/4bbb0885b569c641efc6332cb00c91ba155047fa))
* **backend:** one log entry per object and call, fewer queries when saving ([#233](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/233)) ([583bb0d](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/583bb0da53128e95729a684962fea5b06a319553))
* **backend:** save the invitation in a constant number of queries ([#186](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/186)) ([6e30fb0](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/6e30fb0342a01c3936c86ba1a2a21d39cf1023f8))
* **frontend:** one back button on every subpage ([#223](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/223)) ([5be8b58](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/5be8b588e79a3890abd7e46dda2235311af53ab6))
* load the assignment competitions in a constant number of queries ([#178](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/178)) ([24ee786](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/24ee786ac15ab5c6fe853f325dd404144b66dc6f))
* load the assignment grid and its options in a constant number of queries ([#179](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues/179)) ([420f4e3](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/commit/420f4e365f5d5ac8309993da290a61487e49411e))

## [0.6.0-alpha.1] - 2026-12-17

The fifth alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Back button on the event page:** the event page has a _Back_ button that returns to the page the user came from, such as the upcoming or past events or the event search, with the search, tab and filter as they were and the same scroll position. The lists keep them in the URL (`?q=`, `tab`, and the filter fields). Without a page to go back to, e.g. after opening a link directly, the button goes to the upcoming events.
- **Permission to apply:** applying for competitions takes the new permission _Can apply for competitions_ (`competition.apply_competition`) besides a member group of one of the competition's categories. The member groups of all categories have it (existing ones get it with a migration, new categories' groups too), so everyone who may apply today still may. Users who may only view competitions can be left without it; they no longer see the apply button. `GET /api/events/` and the competition endpoints return `can_apply`.
- **E-mail form:** users with the new permission _Can send e-mails to users_ (`accounts.send_email`) find _Send e-mail_ in the Admin menu. The admin and observer groups of every category have it (existing ones get it with a migration), superusers always, and it can be given to other users and groups in the admin; being a staff member is not enough. The endpoints check it as well. They write an e-mail to users picked one by one, to all members of a user group, optionally only those whose current (highest) license is the one chosen, and to further addresses; single users can be removed from the list again. Each recipient gets their own e-mail, so nobody sees the others' addresses, with a line naming the sender, and answers go to the sender. Users who are deactivated, deleted, hidden or without an address are not offered. At most 500 recipients. The e-mail is not saved: it is handed to the background mail job (`send_plain_mail`, which now takes the reply address), so the audit log has nothing to record. `GET /api/mail/options/`, `GET /api/mail/users/?groups=&licenses=` and `POST /api/mail/`.
- **Error log:** unexpected errors of requests under `/api/` and `/_allauth/` are recorded for staff members: when it happened, the endpoint, the payload (query and body, without passwords, tokens, codes, IBANs and other secrets), the error stack and the user who made the call. The System menu has a new _Error log_ page with a search, filters by state and time, 20 errors per page with a button for older ones, and a state of unread or read. The list filters the loaded errors in the browser at once and, when fewer than three show, asks the server for matching ones in the background. Payload and stack are only on the page of an error, which has its own link to share and a back button. A staff member marks an error as read once; it records who and when, nobody else can mark it again, and it stays readable. `GET /api/errors/` (paged), `GET /api/errors/<id>/`, `POST /api/errors/<id>/read/`. The errors are not part of the audit log.
- **Expenses of an event:** the invitors, head referees and admins enter the expenses of all referees from a new button in the expense form: a row for each referee with travel, meals, accommodation and an amount for each competition day they are present on (days they are not on stay greyed out). A column is filled for everyone at once and can be locked, so that the referees cannot change it. The form is then filled with the amounts: zero shows as a dash, accommodation and meals share one column, and the PDF leaves out columns without any amount (the XLSX keeps them all); the addresses and bank details of the referees are included only if asked for. A split divides the grand total, rounded to half a franc per share, and adds lines for who paid, the date and a signature as a receipt. The head referee asks the referees to confirm: they get a task on the dashboard and an opt-in notification (push or e-mail), may be asked for a missing IBAN, and confirm or change the amounts that are not locked; a change needs the head referee's confirmation before the row is locked. Everyone who may enter the expenses sees their history. `GET/PUT /api/events/<id>/expenses/`, `POST .../request/`, `GET/PATCH .../mine/`, `POST .../mine/confirm/`, `POST .../<referee>/confirm/` and `.../reopen/`, `GET .../log/`.

### Changed

- **Permissions for the operations pages:** the audit log, the error log and the background job pages take the permissions `audit.view_logentry`, `errorlog.view_errorlog` (reading), `errorlog.change_errorlog` (marking an error as read) and the new `errorlog.manage_tasks` (_Can see and run the background jobs_) instead of the staff flag. The _Commission_ group holds them (migrations in `audit` and `errorlog`), so staff members keep their access. The pages and menu entries of the frontend follow the permissions of the user (`permissions` of the profile) instead of `is_staff`: the system menu, the audit log, the error log, the job pages, the tab with the attendance of all competitions (`competition.grade_all_events`) and deleting an application from the database (`competition.purge_application`).
- **Permissions for user management:** deactivating and reactivating users, resetting their login security, assigning them to groups (together with `auth.change_user`) and seeing and changing their full profiles (IBAN) take the new permissions `accounts.deactivate_user`, `accounts.reset_security`, `accounts.assign_groups` and `accounts.view_full_profiles`, and seeing all examinations takes `referee.view_all_examinations`, instead of the staff flag. The _Commission_ group holds them (migrations), so staff members keep their rights; superusers have them anyway. Deactivating users no longer fails for a superuser who is not staff.
- **Commission group:** acting in every category no longer comes from the staff flag. The new group _Commission_ holds the permissions on events, competitions and addresses, and the new permissions _Can act in all categories_ (`competition.manage_all_categories`), _Can invite for any competition_ (`competition.invite_any_competition`), _Can grade and confirm attendance at any event_ (`competition.grade_all_events`), _Can change grades and exams after the edit window_ (`competition.edit_locked_records`) and _Can delete applications from the database_ (`competition.purge_application`). A migration adds every current staff member to the group, so they keep their rights; a user newly marked as staff has to be added to the group (or given the permissions) to get them. The admins of a category still act only in their categories, and superusers can do everything. The scope of a category admin stays the category's admin group: the model permission comes from the group, the check of the event's categories from the category.
- **Why applying is not possible:** the apply button stays visible and is greyed out when the user cannot apply for a competition, with the reason below it: no permission to apply, not a member of the competition's category, a license below the minimum, or the registration period (it opens on …, it closed on …, or it is switched off). Competitions return `apply_blocked` (`permission`, `category` or `license`); `can_apply` is false for the first two. A referee who withdrew an application can apply again while registration is open; the withdrawn application is applied again instead of a second one being created.
- **My events in the upcoming events:** the list of upcoming events shows by default only the user's own events: those with a category the user is a member, administrator or observer of (`in_my_categories` of the event), events with an active application, and events the user manages or invites for. The license and the registration period do not matter. A switch above the list (_My events_, kept in the URL as `?all=1`) shows all events.
- **Grades list, faster filters:** the grades list loads the 100 latest grades and filters them in the browser; only when fewer than 3 match, the server is asked in the background for the matching grades. A button loads the next 100 (disabled with a hint once there are no more). `GET /api/grades/` returns at most 100 grades per page (#196).
- **Exams list, faster filters:** the exams list loads the 50 latest exams and filters them in the browser; only when fewer than 3 loaded exams match, the server is asked in the background and the answer is added. A button at the bottom loads the next 50, and is off, with a hint, when there are no more. `GET /api/examinations/` returns at most 50 exams per page (#198).

### Fixed

- **Background mail and notifications:** e-mails of the background tasks (invitations, the accommodation list, plain mails, push notifications) go out one at a time, so one address that fails no longer loses the others, and the task tries again, up to five times with a longer wait each time, for those that failed only. Tasks have a time limit of 10 minutes. The digest of new registrations for the approvers who want it at once is written in the background instead of in the request that confirms the address, and turning on the calendar feed builds it in the background. Events and competitions have an index on their start. The unused `competition.tasks.send_mails` task is gone.
- **One log entry per object and call:** assigning referees to a competition with a draft, saving and sending an invitation in one step, and changing an application's status no longer write the same application or invitation twice to the audit log (and no longer log a status that was never kept). The event form does not save days that did not change, which also stops them from rebuilding the calendar feeds. Saving the attendance and the grades looks up the grades, exams and attendance once for all referees, and the invitation changes its rows in bulk. `audit.bulk_delete` deletes many objects with one entry each.
- **Audit log:** saving a form without changes no longer logs dates as changed (the same moment in another time zone counted as a change, so every save of the event form logged the event and all its days). Background tasks run in a transaction, so a change and its log entry are saved together or not at all. Saving an audited object looks up the names of foreign keys only for those that changed, which takes about a third fewer queries.
- **Notifications in the background:** the push and e-mail notifications for new invitations, changed application statuses and accounts awaiting approval are looked up and built by the background worker once the change is saved, no longer within the request.

### Security

- **No error details for users:** an unexpected error in the API now always answers with a generic message, whichever view raised it, and the details go to the error log instead of the server log only. Only errors raised as `UserFacingError` (the refused steps of the expense confirmation) show their own short, translated message.

## [0.5.0-alpha.1] - 2026-12-14

The fourth alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Assigning referees to several competitions:** the Admin menu has _Assign referees_ (for staff members and invitors). Choose competitions of one or several events, then a grid shows the referees who applied or are assigned in rows and the competitions in columns, with who applied, who is picked and who is invited. A referee picked more than once is marked with a warning (details on hover or click). Referees and whole user groups can be added, rows and columns hidden (the picks stay), and competitions with enough referees hidden in one click. A competition whose invitation was sent changes only with Shift and click. Saving selects the referees and sends nothing; an overview then shows for each competition how many referees are picked and whether its invitation is not started, a draft or sent, with a button to its invitation page, which continues from the picks. `GET /api/competition/assignment/options/` (#14).
- **Assigning several competitions at once (backend):** `GET /api/competition/assignment/?competitions=1,2,3` returns the grid of referees and competitions with each referee's applications, picks, sent invitations and overlapping appointments outside the grid; `PUT` saves the picks per competition. Picked referees become selected, nothing is sent, and a competition with a draft or sent invitation gets the change in its draft. `GET /api/competition/assignment/competitions/` lists the competitions the user may invite for on a day (#14).
- **Travel groups in invitations:** the invitor can set up travel groups (carpools, G1 to Gn) and put the invited referees into them. The e-mail marks each referee with their group and lists the members of each group. The referee table shows each referee's postal code and city on larger screens and can be sorted by every column. The e-mail leaves out addresses, since users may hide them (#129).
- **Grades under the Admin menu:** the Admin menu lists all grades, the latest first, with the referee, the event or exam, the grade and who entered it, and filters by name, kind (event or exam), with or without a grade, and date. A click on a row opens the grade with its notes, which are read and changed by the same people as before; who may read, add and change grades does not change. `GET /api/grades/` (paged).
- **Exams under the Admin menu:** a new Admin menu lists the examinations, the latest first, with the candidate, license, result, grade, chief examiner and event, and filters by name, license, result and date. Staff members see all exams, examiners those of their licenses (levels) and category admins those of their region (candidates in the category's member group, and exams taken at its competitions), read only. Examiners with the add permission record exams from a form, optionally with a grade and notes and the event it was taken at, whose address the exam takes. Those who record exams change them from the exam's page, at any time (the change log shows who changed what), including the grade and its notes: `PATCH /api/examinations/` with the exam's `id`. Each exam has a page with its change log for staff members, and a click on a row of the list opens it (#133).
- **Audit log (backend foundation):** an `audit` app records changes to chosen models with the user, the time, the source and the changed values, in the same transaction as the change. Entries are immutable (on PostgreSQL the database enforces it) and can be read by staff members at `/api/log/` with filters. No model is logged yet; the entity groups follow in separate changes (#143 to #147), the interface last. See `docs/audit-log.md`.
- **Audit log for users:** changes to users (including their groups), referee profiles and accounts are recorded. Deleting and restoring an account show as such. Anonymising an account removes its log entries and leaves one entry saying when it happened; registrations that expire or are replaced leave nothing in the log (#143).
- **Audit log for events:** changes to events and competitions are recorded, including archiving, deleting and restoring an event, and the categories of a competition. Competitions also show on their event (#144).
- **Audit log for locations and addresses:** changes to locations and addresses are recorded. The log of an address goes when the address is deleted, which includes the personal address of an anonymised referee (#145).
- **Audit log for grades and exams:** changes to grades and exams are recorded and show on the referee, including deleting and restoring them. The personal note of a grade is not logged, since only the referee may read it. Anonymising a referee removes their grades and exams from the log (#146).
- **Audit log for invitations and accommodation requests:** changes to invitations, to who is invited with which role, and to accommodation requests are recorded. They show on the competition and on the event. Saving an invitation changes only the referees who were added, removed or got another role. Anonymising a referee removes the log of their invitations and requests (#147).
- **Audit log for applications:** applications and the accommodation offers of an event are recorded too. Applications show their status changes and appear on the competition, offers on the event. Anonymising a referee removes the log of their applications (#141).
- **Change log in the app:** staff members see the change log on the page of an event, on the invitation page of a competition and in the window to edit a user. It starts collapsed, loads the last 20 changes when opened, shows older ones on request, and can be filtered by action, source, kind of object and date. Grades, exams and the personal address of a user now show on the user (#141).
- **Worker page:** staff members find two pages in a new System menu: scheduled jobs and job history. The first shows the periodic tasks of the background worker with their schedule and last run, can switch them on or off and run one now, the second lists the runs of all tasks, filtered by state, task name and date, with the result or error of each (#142).
- **Expense form:** the invitors, head referees and admins of an event download a form for the referees' costs as a PDF to print or an XLSX file to edit. It lists the referees by role with their address, columns for travel, accommodation and meals and for the referee expenses of each competition day (greyed out for days they are not invited to), a total and a signature, and optionally their bank details. Until the attendance is recorded it lists everyone invited; afterwards those who attended. It is on the details page of the event.
- **Category filter on the assignment page:** the competition picker has a category filter, which lists the categories of the competitions on offer and shows only the competitions of the chosen one. The days offered follow the category. It filters the competitions already loaded, so it takes no further requests.

### Changed

- **Referee table in invitations:** the invitation page shows each referee's licenses and can sort and filter the referees (#157).
- **Notifications in the profile:** the profile lists the notifications as ticked items (#156).
- **Admin sign-in:** the sign-in pages of the admin area are styled like the app (#182).
- **Grade API:** the grade API is split into endpoints for a referee's own grades, for admins and for everyone else, and each user gets only the fields they may see (#173).
- **Production stack:** the production containers rotate their logs, have healthchecks for the Celery worker and beat, run with a read-only root file system (Django) and no-new-privileges, and the Postgres and Valkey images are pinned by digest. The development stack publishes its web ports on 127.0.0.1 only and no longer sets fixed container names.

### Removed

- **Production stack:** flower is removed from the production stack, together with `FLOWER_BASIC_AUTH`; the background worker is monitored in the app.

### Fixed

- **Assignment competitions:** `GET /api/competition/assignment/competitions/` loaded the whole referee grid and queried per competition, which took several seconds with many competitions. It now takes a constant number of queries, decides in the database which competitions the user may invite for, and lists by default only the competitions of the next 30 days; `?start=` and `?end=` (YYYY-MM-DD) narrow the days, and the competition picker has a start and an end date. The picker gets only the details of the competitions and when their invitation was sent; the counts of the grid are loaded for the chosen competitions only, at most 10 (`GET` and `PUT /api/competition/assignment/`).
- **Assignment grid and options:** `GET /api/competition/assignment/` took about 8 queries per competition (picks, invitations and overlapping appointments one by one) and `GET /api/competition/assignment/options/` one query per user group. Both now take a constant number of queries.
- **Invitations:** saving an invitation and marking it as sent take a constant number of queries (#186, #187).
- **Audit log:** the labels keep their capitals (#185).
- **Calendar feed:** errors of the calendar feed are answered in plain text (#188).

### Security

- **Registration does not reveal addresses:** registering with an address that already has an account no longer says that it is in use. The form gives the same answer as for a new registration, and the owner of the address gets an e-mail that says they already have an account, with their username and the login link (nothing is sent to registrations still waiting for approval).
- **Plain API errors:** every error under `/api/` and `/_allauth/` is short JSON with a generic message: unknown paths (404), server errors (500), failed CSRF checks and malformed requests no longer return HTML pages, and a missing object no longer names its model. The API renders JSON only (the browsable API remains in local development), answers every `Accept` header with JSON, refuses `OPTIONS` (it described the serializers' fields) and no longer quotes the JSON parser's message.

## [0.4.0-alpha.1] - 2026-12-13

The third alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Calendar feed:** referees can subscribe to their events in their calendar app with a personal URL, turned on in their profile; invitations show as busy, selected applications as tentative and other applications as free.
- **Accommodation:** events can offer accommodation; referees choose an offer, or none, with their first application for the event, and the invitation page shows their choice. Admins and invitors get the requests of the invited referees as a CSV file or by e-mail.
- **Overlapping invitations:** saving or sending an invitation warns when invited referees are already selected for, invited to or took part in another competition at the same time, lists them with those appointments, and goes ahead only once the invitor confirms.

### Changed

- SwissRef is now licensed under the GNU Affero General Public License v3.
- The repository is renamed to SwissRef, and the links point to the new name.
- Django 6.0.11.

### Fixed

- Password reset e-mails are sent in the background, so a slow mail server no longer holds up the request.
- The profile page is tidier, and its security cards can be collapsed.

## [0.3.0-alpha.1] - 2026-12-10

The second alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Dashboard:** a start page after login.
- **Events:** event statuses, event search and automatic archiving; deleted events can be restored in the Django admin and are pruned after a year.
- **Notifications:** push and e-mail notifications; the app can be installed.
- **Invitations:** the referees and users to add to an invitation can be searched.
- **Grades and exams:** a searchable history page with a compact view and notes edited in a modal; the linked grade is shown in the exam details; single grades and exams can be soft deleted and become read-only four weeks after they were recorded.
- **Observers:** observers can grade; the observer role is offered only to referees in an observer group, and permissions follow the role rules.
- **User management:** groups can be assigned from the user list; accounts can be deactivated, soft deleted and anonymised, and hidden from the lists of users and referees; on smaller screens the user list folds its details and actions.
- **Accounts:** the refresh token is kept in an HttpOnly cookie; the logged-in devices are listed and can be logged out.
- **Interface:** the SwissRef logo, brand colours and HTML e-mails.
- Each release publishes an SBOM of each image, and there is a deployment guide for two domains.
- Coverage reports and django-silk profiling in development.

### Changed

- Node 26 in CI and the Docker images.
- Dependency updates.

### Fixed

- House number, postal code and country are optional; applications of deleted events are hidden.
- Server texts reload when the language changes; the multi-select menu uses one listbox pattern.

### Security

- The second factor is required on every login path, and links in e-mails expire sooner.

## [0.2.0-alpha.1] - 2026-12-02

The first alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Events and applications:** referees apply for events and their competitions; their own applications can be filtered, paged and searched on a page of their own.
- **Invitations:** organisers select applicants, add referees with roles, and send the invitation by e-mail, or mark it as sent and copy the e-mail text.
- **After the event:** a list of past events with open attendance, where organisers confirm attendance and grade the referees.
- **User management:** a user list, and creating, editing and deleting users.
- **Accounts:** log in with django-allauth and JWTs, with optional two-factor authentication; registration and login are protected against bots.
- **Languages:** the interface and the e-mails are in English, German and French; the language and the theme are saved on the account.
- **Interface:** a frontend in line with the design guideline, usable on phones and checked for accessibility; the footer shows the version.
- Docker setup for development and production, with healthchecks and limited secrets; Valkey instead of Redis; the backend served from a domain of its own.
- CI runs the backend tests on SQLite and Postgres, checks for missing migrations, lints, formats and tests the frontend, and builds and smoke-tests the production stack.

[0.6.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.5.0-alpha.1...v0.6.0-alpha.1
[0.5.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.4.0-alpha.1...v0.5.0-alpha.1
[0.4.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.3.0-alpha.1...v0.4.0-alpha.1
[0.3.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.2.0-alpha.1...v0.3.0-alpha.1
[0.2.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/releases/tag/v0.2.0-alpha.1
