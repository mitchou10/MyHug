# Changelog

## [0.77.0](https://github.com/mitchou10/MyHug/compare/v0.76.0...v0.77.0) (2026-12-11)


### Features

* **models:** a judge of pairs and a rating are measured, the texts a model writes are not ([a59478d](https://github.com/mitchou10/MyHug/commit/a59478d61d0b42cbebeaa64519d5a9be96a3dd5c))
* **models:** a model can declare the new tasks and say it makes an image, a sound or a video ([89c0836](https://github.com/mitchou10/MyHug/commit/89c0836a2015fa7ce70a9f07460b3eafe0ede80f))
* **models:** a version says which annotation it was trained on, and the annotation lists them ([d4af1f9](https://github.com/mitchou10/MyHug/commit/d4af1f9476c1d0ed6aade8b9f62adc2c0532bcc9))
* **sdk:** a preannotator can write the text of a row, and a model for a pair is tested end to end ([5c3123b](https://github.com/mitchou10/MyHug/commit/5c3123bdb0257ce7e240006de3ce7c911493f808))


### Bug Fixes

* **backend:** the openapi file does not hold the version of a release, stale at each one ([#327](https://github.com/mitchou10/MyHug/issues/327)) ([19a1d9d](https://github.com/mitchou10/MyHug/commit/19a1d9d7e3aab39fae6ef2dba2a699ce90d08696))
* **backend:** the version of the release in the openapi file ([764e169](https://github.com/mitchou10/MyHug/commit/764e169af01c501ddc461e7847b1c0499cc87ca7))

## [0.76.0](https://github.com/mitchou10/MyHug/compare/v0.75.0...v0.76.0) (2026-12-11)


### Features

* **backend:** a preference task, a prompt and two outputs, which one is better ([5cb55f2](https://github.com/mitchou10/MyHug/commit/5cb55f2151015a26bb4f3a0860f268cc964e7c46))
* **frontend:** a preference task, two outputs side by side in a fair order ([9220bd4](https://github.com/mitchou10/MyHug/commit/9220bd48f9e98f59ec4c5d22a6e563c13c83ae39))
* **sdk:** task.prefer and an example that judges pairs of answers ([916ebef](https://github.com/mitchou10/MyHug/commit/916ebef7cd45bfcf549906c55b187e7d69eeb357))


### Bug Fixes

* **backend:** lint, types and the openapi version of the preference task ([393bcd1](https://github.com/mitchou10/MyHug/commit/393bcd147433bbdda3827251582537966e42b9ad))
* **frontend:** a preference starts on the last two columns and says it has fixed choices ([15637fa](https://github.com/mitchou10/MyHug/commit/15637fa18985548a88eee77fd3654ca9d0635498))

## [0.75.0](https://github.com/mitchou10/MyHug/compare/v0.74.1...v0.75.0) (2026-12-11)


### Features

* **annotations:** a new annotation step by step, the dataset, then the task, then its settings ([2fde9be](https://github.com/mitchou10/MyHug/commit/2fde9be0ef9ed6628fd8c25af8f28cb8b31c7808))
* **frontend:** the new model and dataset buttons explain how to make one, with curl or the SDK ([b664180](https://github.com/mitchou10/MyHug/commit/b6641803a4c6dc090870e2637335c5f698704002))

## [0.74.1](https://github.com/mitchou10/MyHug/compare/v0.74.0...v0.74.1) (2026-12-11)


### Bug Fixes

* **deploy:** pass the Buy me a coffee and contact settings to the frontend ([923013a](https://github.com/mitchou10/MyHug/commit/923013afabef6f777b07d88fd8ee5d41f3d78717))

## [0.74.0](https://github.com/mitchou10/MyHug/compare/v0.73.0...v0.74.0) (2026-12-11)


### Features

* **deploy:** a "we'll be back soon" page while the app does not answer ([d50bcb4](https://github.com/mitchou10/MyHug/commit/d50bcb42316692996a8cd14b21bf891b2d500608))
* **deploy:** a FR/EN switch on the maintenance page ([8ed2616](https://github.com/mitchou10/MyHug/commit/8ed2616579463b3f10b4c83a28ae9114b3d58f3e))


### Bug Fixes

* **keycloak:** show MyHug on the login page instead of App ([8dc630c](https://github.com/mitchou10/MyHug/commit/8dc630cca82fd89a1cba0b28e564608430ec616f))
* **ui:** show MyHug in the footer of the landing page instead of App ([8826361](https://github.com/mitchou10/MyHug/commit/88263610c3c82047d1add7eb8b9a2026e798898e))

## [0.73.0](https://github.com/mitchou10/MyHug/compare/v0.72.0...v0.73.0) (2026-12-11)


### Features

* **frontend:** a Contact page, linked from the footer and the profile menu ([829e609](https://github.com/mitchou10/MyHug/commit/829e60998c7acc2708885e1a69b9e9c4a89f905a))
* **frontend:** keep the Buy me a coffee button in the sidebar of the app ([5593868](https://github.com/mitchou10/MyHug/commit/5593868be1c0d97663b34b1571c8b1170ad3a17e))

## [0.72.0](https://github.com/mitchou10/MyHug/compare/v0.71.1...v0.72.0) (2026-12-11)


### Features

* **frontend:** a Buy me a coffee button in the header, only when the deployment gives a page for it ([2a14622](https://github.com/mitchou10/MyHug/commit/2a1462250fe1a8bef31fd7815ac8a9396086ffff))

## [0.71.1](https://github.com/mitchou10/MyHug/compare/v0.71.0...v0.71.1) (2026-12-11)


### Bug Fixes

* **ui:** show MyHug as the brand name instead of App ([92cc20d](https://github.com/mitchou10/MyHug/commit/92cc20d97b97e0cbf3491d9c8af9115275b18a00))

## [0.71.0](https://github.com/mitchou10/MyHug/compare/v0.70.1...v0.71.0) (2026-12-10)


### Features

* **annotation:** text to text, write or correct the text a row should give, on the backend ([1b1a04a](https://github.com/mitchou10/MyHug/commit/1b1a04ae2ec0e762aaeb0a0e8fb74aeaa5d18f72))
* **annotation:** text to text, write or correct the text a row should give, on the screen ([bf3f98b](https://github.com/mitchou10/MyHug/commit/bf3f98bb0ccb85fdaf8554f14034dfe7e72e473d))
* **home:** a word of welcome and a card for each page, with what it is for ([e883457](https://github.com/mitchou10/MyHug/commit/e88345734a373f9406d77292a54406a0494442c1))

## [0.70.1](https://github.com/mitchou10/MyHug/compare/v0.70.0...v0.70.1) (2026-12-10)


### Bug Fixes

* **datasets:** the heart of a dataset likes and unlikes it ([553acd7](https://github.com/mitchou10/MyHug/commit/553acd7e18d4c29532f582ab5ecce5b297be99f2))

## [0.70.0](https://github.com/mitchou10/MyHug/compare/v0.69.0...v0.70.0) (2026-12-10)


### Features

* **annotation:** rate an image, a sound, a video or a series, on the backend ([8484cae](https://github.com/mitchou10/MyHug/commit/8484cae098d246b1d282513fe74c378a46066c18))
* **annotation:** rate an image, a sound, a video or a series, on the screen ([b012784](https://github.com/mitchou10/MyHug/commit/b012784bb7266c4bf0962e42b7fbd6f1b872d9b2))
* **annotations:** a page with every task of annotation and where the person stands ([80531b4](https://github.com/mitchou10/MyHug/commit/80531b47106328858d2388075675b8049e69d511))
* **annotations:** list every task of every dataset the person can see ([62f12f8](https://github.com/mitchou10/MyHug/commit/62f12f8fe109ca4ce988b2ce74e74beae1039afe))
* **sdk:** a preannotator can rate an image, a sound, a video or a series ([a57d298](https://github.com/mitchou10/MyHug/commit/a57d2983297a377c1e679424b5a9e157314eb4ae))


### Bug Fixes

* **annotations:** the badge of a status is singular, the filter keeps the plural ([d9df5be](https://github.com/mitchou10/MyHug/commit/d9df5be949f7041821671d9d1f13ec39d2d4315f))

## [0.69.0](https://github.com/mitchou10/MyHug/compare/v0.68.0...v0.69.0) (2026-12-10)


### Features

* **collections:** add, remove, reorder and annotate the items of a collection ([1f20510](https://github.com/mitchou10/MyHug/commit/1f20510b449977b5808136461f37b040c0d71f1a)), closes [#213](https://github.com/mitchou10/MyHug/issues/213)
* **collections:** create, list, read, edit and delete a collection ([71483e0](https://github.com/mitchou10/MyHug/commit/71483e0af6c2c12a6355e9b066bf38a1f1b3355b)), closes [#212](https://github.com/mitchou10/MyHug/issues/212)
* **collections:** like a collection and sort the list by likes ([a649917](https://github.com/mitchou10/MyHug/commit/a649917bdff1d07d3de53a14c98fabb1fe295388)), closes [#214](https://github.com/mitchou10/MyHug/issues/214)
* **collections:** the frontend uses the API and drops the in-memory store ([ae775f7](https://github.com/mitchou10/MyHug/commit/ae775f7723b002368bd9da09ee3dc73b45dcc2e2)), closes [#215](https://github.com/mitchou10/MyHug/issues/215)
* **sdk:** client.collections, blocking and asyncio ([bee92d4](https://github.com/mitchou10/MyHug/commit/bee92d4b6a306613cbba5413688301653ce9335d)), closes [#216](https://github.com/mitchou10/MyHug/issues/216)

## [0.68.0](https://github.com/mitchou10/MyHug/compare/v0.67.0...v0.68.0) (2026-12-10)


### Features

* **inference:** a call to a model waits in a queue and a runtime takes it ([b27cf4a](https://github.com/mitchou10/MyHug/commit/b27cf4aef82b52d6b0e396a98022ecbfcb83fa04)), closes [#270](https://github.com/mitchou10/MyHug/issues/270)
* **inference:** privacy, limits and trust of a model that takes calls ([d5a8518](https://github.com/mitchou10/MyHug/commit/d5a8518b3a5e65f4a94377a56c76eb4c81e39113)), closes [#274](https://github.com/mitchou10/MyHug/issues/274)
* **models:** show a model online and try it through the queue ([ce975d6](https://github.com/mitchou10/MyHug/commit/ce975d63b545e05d2a7e29f5ed4ac5458699e01e)), closes [#273](https://github.com/mitchou10/MyHug/issues/273)
* **sdk:** serve a model, register, take the calls and answer ([a7afe1f](https://github.com/mitchou10/MyHug/commit/a7afe1f3cf74761528a293c8c48a94e1b85811ac)), closes [#272](https://github.com/mitchou10/MyHug/issues/272)


### Bug Fixes

* **frontend:** the fake models API gives the new switch of a model ([f9899c7](https://github.com/mitchou10/MyHug/commit/f9899c764bd0b56b9f165ed54bb9c80391bf6f7d))

## [0.67.0](https://github.com/mitchou10/MyHug/compare/v0.66.0...v0.67.0) (2026-12-09)


### Features

* **models:** a model says it is there and which versions it serves ([16e8acb](https://github.com/mitchou10/MyHug/commit/16e8acbe6bdf42d86bf3ccc1cbe46f1d463548b3)), closes [#269](https://github.com/mitchou10/MyHug/issues/269)
* **models:** aliases of a version (latest, production) ([66d20a5](https://github.com/mitchou10/MyHug/commit/66d20a554b6322c81c350a10b20075bed8ba804e)), closes [#271](https://github.com/mitchou10/MyHug/issues/271)

## [0.66.0](https://github.com/mitchou10/MyHug/compare/v0.65.0...v0.66.0) (2026-12-09)


### Features

* **models:** a version says its input, its output and its parameters ([fc8e668](https://github.com/mitchou10/MyHug/commit/fc8e668595998c84e274ad0aa04b4938911353a3))
* **models:** a version says which datasets it was trained on ([f3d839a](https://github.com/mitchou10/MyHug/commit/f3d839acb5d5e6ad7b6ed1af4542944e5ab435d9)), closes [#198](https://github.com/mitchou10/MyHug/issues/198)
* **models:** register the metrics of a version and give it a headline ([9171896](https://github.com/mitchou10/MyHug/commit/9171896c097b2b77115dea79bd0b7da710c49167)), closes [#199](https://github.com/mitchou10/MyHug/issues/199)
* **sdk:** publish a model with its contract, its metrics and its datasets in one call ([a5bcfc1](https://github.com/mitchou10/MyHug/commit/a5bcfc122b4f9ea51e62553f5b2d73e6d9d16871)), closes [#200](https://github.com/mitchou10/MyHug/issues/200)

## [0.65.0](https://github.com/mitchou10/MyHug/compare/v0.64.0...v0.65.0) (2026-12-09)


### Features

* **sdk:** the interface to write a trainer and run it ([0f47136](https://github.com/mitchou10/MyHug/commit/0f47136ad9906332e9f8d2ac868761a77d04980b))
* **training:** a queue of training jobs that a registered trainer takes ([39b9fdf](https://github.com/mitchou10/MyHug/commit/39b9fdf9a391d64ee8949f8acf16bec334f34984))
* **training:** a registry of trainers that say what they can train ([83d3c41](https://github.com/mitchou10/MyHug/commit/83d3c41cec380b9c1104aa2360fd8a7f5d6c12ea))
* **training:** give the trainer the rows to learn from through signed addresses ([89762c2](https://github.com/mitchou10/MyHug/commit/89762c2246e76385faa56c215e25b2a8279d8ae2))
* **training:** privacy, limits and trust of a trainer ([389b7ca](https://github.com/mitchou10/MyHug/commit/389b7ca016f9024b7c2f6b77c5e7b6bbe251b723))
* **training:** the result of a training is a version of a model, scored by the platform ([b71985e](https://github.com/mitchou10/MyHug/commit/b71985e5b0b2ddff5bb9730a10ab33ad64b2c2fd))
* **training:** train a model from the app and follow the job ([a5a78da](https://github.com/mitchou10/MyHug/commit/a5a78daf188c4243a60118e941f0506eb0dfeca4))
* **training:** use a trained model to preannotate and train it again ([02bb65b](https://github.com/mitchou10/MyHug/commit/02bb65b4d9b3484d3339cd072eb301b358e9671b))


### Bug Fixes

* **training:** give the schemas of training their own names ([a99f581](https://github.com/mitchou10/MyHug/commit/a99f581fe146b614a065c50f18721b2c3759d9e5))

## [0.64.0](https://github.com/mitchou10/MyHug/compare/v0.63.0...v0.64.0) (2026-12-08)


### Features

* **deploy:** deploy each stable release by default ([75df704](https://github.com/mitchou10/MyHug/commit/75df7041b416e91bebf20fb13522cb56fad6bbb4))


### Bug Fixes

* regenerate openapi.json, the frontend types and the SDK models ([aaaa1b7](https://github.com/mitchou10/MyHug/commit/aaaa1b702d10e4b9b3f6c30c907320dd91487c2a))

## [0.63.0](https://github.com/mitchou10/MyHug/compare/v0.62.0...v0.63.0) (2026-12-08)


### Features

* **datasets:** turn the pages of the list of files ([201d464](https://github.com/mitchou10/MyHug/commit/201d4643ab9c9dcb6b4ce5c6c3b2547bbcf941b4))

## [0.62.0](https://github.com/mitchou10/MyHug/compare/v0.61.1...v0.62.0) (2026-12-08)


### Features

* **datasets:** open a task of annotation from its whole card ([2c1aee3](https://github.com/mitchou10/MyHug/commit/2c1aee3e084f02273b1bc9ed8acdf7b1512e14dc))

## [0.61.1](https://github.com/mitchou10/MyHug/compare/v0.61.0...v0.61.1) (2026-12-08)


### Bug Fixes

* **keycloak:** style the GitHub button and the password field like the other controls ([f6bd67f](https://github.com/mitchou10/MyHug/commit/f6bd67fd92667abae00577b7ff6e376444de8ca5))

## [0.61.0](https://github.com/mitchou10/MyHug/compare/v0.60.2...v0.61.0) (2026-12-08)


### Features

* **datasets:** turn the pages of the preview of images, sounds and videos ([#228](https://github.com/mitchou10/MyHug/issues/228)) ([a6232a3](https://github.com/mitchou10/MyHug/commit/a6232a3222a5f49683145921a2ec0d7bdbdda59c))

## [0.60.2](https://github.com/mitchou10/MyHug/compare/v0.60.1...v0.60.2) (2026-12-08)


### Bug Fixes

* **datasets:** list the real files of a dataset and make them downloadable ([62b9808](https://github.com/mitchou10/MyHug/commit/62b98083373d08e6fc630447bd49c85f61634d86))

## [0.60.1](https://github.com/mitchou10/MyHug/compare/v0.60.0...v0.60.1) (2026-12-08)


### Bug Fixes

* **datasets:** play the real sounds and videos in the preview of a dataset ([8d0b319](https://github.com/mitchou10/MyHug/commit/8d0b3197fbc77959604a4f7e593aa7143ce1e636))
* **datasets:** show the real images in the preview of a dataset of images ([d197d16](https://github.com/mitchou10/MyHug/commit/d197d165979c941476c3e8e63cfc28b3a9667b6a))

## [0.60.0](https://github.com/mitchou10/MyHug/compare/v0.59.2...v0.60.0) (2026-12-08)


### Features

* **frontend:** a bear for the favicon and MyHug as the title of the tab ([8296aeb](https://github.com/mitchou10/MyHug/commit/8296aeb3612534fb6fbc7f1cedf8bd375395b497))
* show the version of the backend and of the frontend in the profile ([dd25b3f](https://github.com/mitchou10/MyHug/commit/dd25b3fcbabb22d27eb5a2d4e990ccbef6a6e414))

## [0.59.2](https://github.com/mitchou10/MyHug/compare/v0.59.1...v0.59.2) (2026-12-08)


### Dependencies

* run on Python 3.15 ([e4eb60e](https://github.com/mitchou10/MyHug/commit/e4eb60e03616eaa5353112a74a67b31ba7d51812))

## [0.59.1](https://github.com/mitchou10/MyHug/compare/v0.59.0...v0.59.1) (2026-12-08)


### Bug Fixes

* **collections:** read the datasets from the API, not from the mock data ([c03c893](https://github.com/mitchou10/MyHug/commit/c03c8932c4d048863a7117ac70cc2592cdb11dff))

## [0.59.0](https://github.com/mitchou10/MyHug/compare/v0.58.0...v0.59.0) (2026-12-08)


### Features

* **frontend:** write the landing page about MyHug ([8bc9f1b](https://github.com/mitchou10/MyHug/commit/8bc9f1b2363a2ea49f78d362ccc7bdaf731934b7))


### Bug Fixes

* **deploy:** ignore whitespace around the version to deploy ([5da6c2e](https://github.com/mitchou10/MyHug/commit/5da6c2e644bc5ffd91450db4e0dcf6c00e74e878))
* **release:** no component on the root package, so a release of it alone is tagged ([a9bc6ad](https://github.com/mitchou10/MyHug/commit/a9bc6ad882d05e1ce0cfa0ba9174662423d0b9e4))


### Code Refactoring

* **models:** remove MLflow, the platform keeps its models itself ([5eaf687](https://github.com/mitchou10/MyHug/commit/5eaf687f9821e1bd5710a1961692e836165f355d)), closes [#196](https://github.com/mitchou10/MyHug/issues/196)

## [0.58.0](https://github.com/mitchou10/MyHug/compare/v0.57.0...v0.58.0) (2026-12-08)


### Features

* **deploy:** deploy the released images to a VPS with docker compose ([2d14b5f](https://github.com/mitchou10/MyHug/commit/2d14b5f7470726883477e195517bf4572b7d926e))
* **deploy:** sign in with GitHub through Keycloak ([8281ac9](https://github.com/mitchou10/MyHug/commit/8281ac9105efb1cd371d2a298c2f76a392906ed8))

## [0.57.0](https://github.com/mitchou10/MyHug/compare/v0.56.0...v0.57.0) (2026-12-08)


### Features

* **preannotation:** proposals for time series ([dc28b01](https://github.com/mitchou10/MyHug/commit/dc28b018d2e26d5df1f4213cf845c2346eb10d2b)), closes [#187](https://github.com/mitchou10/MyHug/issues/187)

## [0.56.0](https://github.com/mitchou10/MyHug/compare/v0.55.0...v0.56.0) (2026-12-08)


### Features

* **preannotation:** proposals for the tracking of objects in a video ([f37c8a7](https://github.com/mitchou10/MyHug/commit/f37c8a7745cf3c6a6b360397643ce38f1c1be502)), closes [#186](https://github.com/mitchou10/MyHug/issues/186)

## [0.55.0](https://github.com/mitchou10/MyHug/compare/v0.54.0...v0.55.0) (2026-12-08)


### Features

* **preannotation:** interactive proposals of a shape from a click or a box ([4f0956a](https://github.com/mitchou10/MyHug/commit/4f0956a815158179fdad688080474ab5a66e422d)), closes [#171](https://github.com/mitchou10/MyHug/issues/171)

## [0.54.0](https://github.com/mitchou10/MyHug/compare/v0.53.0...v0.54.0) (2026-12-08)


### Features

* **preannotation:** proposals for sounds and videos ([4093a9f](https://github.com/mitchou10/MyHug/commit/4093a9fa7369247bd23abb78c2fd4e56238eb21d)), closes [#174](https://github.com/mitchou10/MyHug/issues/174)

## [0.53.0](https://github.com/mitchou10/MyHug/compare/v0.52.0...v0.53.0) (2026-12-08)


### Features

* **preannotation:** proposals for the description of the columns of a table ([b8a5d06](https://github.com/mitchou10/MyHug/commit/b8a5d0676311b03d4ecde4bfe7e9b8ffd49b54b6)), closes [#173](https://github.com/mitchou10/MyHug/issues/173)

## [0.52.0](https://github.com/mitchou10/MyHug/compare/v0.51.0...v0.52.0) (2026-12-08)


### Features

* **preannotation:** a threshold of confidence and the review ordered by confidence ([d019bc4](https://github.com/mitchou10/MyHug/commit/d019bc44de6a2d001264de1097f9e6ab678cfa8f)), closes [#172](https://github.com/mitchou10/MyHug/issues/172)

## [0.51.0](https://github.com/mitchou10/MyHug/compare/v0.50.0...v0.51.0) (2026-12-08)


### Features

* **sdk:** adapters to call a model by family for each kind of task ([8b6e1b2](https://github.com/mitchou10/MyHug/commit/8b6e1b2fdfeb601bd4d9d23ab18960208cc59fdc)), closes [#170](https://github.com/mitchou10/MyHug/issues/170)

## [0.50.0](https://github.com/mitchou10/MyHug/compare/v0.49.0...v0.50.0) (2026-12-08)


### Features

* **preannotation:** proposals of shapes and points for images ([acf684e](https://github.com/mitchou10/MyHug/commit/acf684efa04c0dfccaa9f41f243b5e9d89201bb1)), closes [#169](https://github.com/mitchou10/MyHug/issues/169)

## [0.49.0](https://github.com/mitchou10/MyHug/compare/v0.48.0...v0.49.0) (2026-12-08)


### Features

* **preannotation:** proposals for images with a simple output ([b22f23a](https://github.com/mitchou10/MyHug/commit/b22f23a6b95c0d41521ce5fae5cec4476ddac48d)), closes [#167](https://github.com/mitchou10/MyHug/issues/167)

## [0.48.0](https://github.com/mitchou10/MyHug/compare/v0.47.0...v0.48.0) (2026-12-08)


### Features

* **preannotation:** privacy, limits and trust of a preannotator ([3ececb3](https://github.com/mitchou10/MyHug/commit/3ececb3169b784ace038984578af5415e0da9655))

## [0.47.0](https://github.com/mitchou10/MyHug/compare/v0.46.0...v0.47.0) (2026-12-08)


### Features

* **preannotation:** choose a preannotator and follow its run in the annotation space ([7accb18](https://github.com/mitchou10/MyHug/commit/7accb18c2a98edc218a7f46a4e7c222fad42207b))


### Bug Fixes

* **frontend:** type the translation function of the run card ([a9e313f](https://github.com/mitchou10/MyHug/commit/a9e313fa7736836057250b251a105b162ad72c51))

## [0.46.0](https://github.com/mitchou10/MyHug/compare/v0.45.0...v0.46.0) (2026-12-08)


### Features

* **sdk:** the interface to write a preannotator and run it ([35ea18c](https://github.com/mitchou10/MyHug/commit/35ea18c4f4a082227f1efd6f66541c6b7b6f4b5a))

## [0.45.0](https://github.com/mitchou10/MyHug/compare/v0.44.1...v0.45.0) (2026-12-08)


### Features

* **preannotation:** a queue of work that a registered preannotator takes ([4043110](https://github.com/mitchou10/MyHug/commit/40431100bcb0559971253f0a6b62947bc4f60837))


### Bug Fixes

* **frontend:** the runs given to a preannotator are queued or failed ([c77ec62](https://github.com/mitchou10/MyHug/commit/c77ec62fc45acfb28c2c176f309b17f80a37f23c))

## [0.44.1](https://github.com/mitchou10/MyHug/compare/v0.44.0...v0.44.1) (2026-12-08)


### Bug Fixes

* **docker:** take the Debian security fixes in the runtime images ([df64d1f](https://github.com/mitchou10/MyHug/commit/df64d1f8d3dffb3553fe0d1c85160322226b243a))

## [0.44.0](https://github.com/mitchou10/MyHug/compare/v0.43.0...v0.44.0) (2026-12-08)


### Features

* **preannotation:** registry of preannotators that say what they can do ([776ae15](https://github.com/mitchou10/MyHug/commit/776ae15902de58e6510d68e59eb6d4c7a86e9fc4))

## [0.43.0](https://github.com/mitchou10/MyHug/compare/v0.42.0...v0.43.0) (2026-12-08)


### Features

* **annotation:** object tracking in video ([e0a1119](https://github.com/mitchou10/MyHug/commit/e0a1119c07b1e565d4c336934709516a844154c0))

## [0.42.0](https://github.com/mitchou10/MyHug/compare/v0.41.0...v0.42.0) (2026-12-08)


### Features

* **annotation:** agreement between annotators, review of disagreements and consensus ([bcc55d9](https://github.com/mitchou10/MyHug/commit/bcc55d906edd46d16936c9458c1a33d53af15744))

## [0.41.0](https://github.com/mitchou10/MyHug/compare/v0.40.0...v0.41.0) (2026-12-08)


### Features

* **annotation:** regions and tracks on sounds, videos and series ([4c7ad10](https://github.com/mitchou10/MyHug/commit/4c7ad1041aac21353869e5b109d53b969a828f21)), closes [#94](https://github.com/mitchou10/MyHug/issues/94)


### Dependencies

* bump the npm group in /frontend with 6 updates ([4c930f8](https://github.com/mitchou10/MyHug/commit/4c930f810c4a5ba3da6b815b0183685d446a1241))
* bump the python group in /backend with 5 updates ([56d3c02](https://github.com/mitchou10/MyHug/commit/56d3c02852dce44195d051d0ea4f58f007f26455))
* bump the python group in /sdk with 3 updates ([6f0a9e3](https://github.com/mitchou10/MyHug/commit/6f0a9e39040477abac11c889b134b3446220afe0))
* regenerate the OpenAPI schema for the new FastAPI ([d408838](https://github.com/mitchou10/MyHug/commit/d408838271e4f279635918f2b3dd8a607867c05f))
* regenerate the SDK models for the new FastAPI ([9e7c268](https://github.com/mitchou10/MyHug/commit/9e7c2686faad05714e88ecbec244066578c9d4e0))

## [0.40.0](https://github.com/mitchou10/MyHug/compare/v0.39.0...v0.40.0) (2026-12-07)


### Features

* **annotation:** audio, video and time series tasks of the answer type ([fea50c0](https://github.com/mitchou10/MyHug/commit/fea50c0c3145b87920f6c5d4043bcb444a105925)), closes [#93](https://github.com/mitchou10/MyHug/issues/93)

## [0.39.0](https://github.com/mitchou10/MyHug/compare/v0.38.0...v0.39.0) (2026-12-07)


### Features

* **annotation:** preparation of sounds, videos and series ([72338f0](https://github.com/mitchou10/MyHug/commit/72338f0b2ad55aaecd9df2e6084f3da28776a5a2)), closes [#92](https://github.com/mitchou10/MyHug/issues/92)

## [0.38.0](https://github.com/mitchou10/MyHug/compare/v0.37.0...v0.38.0) (2026-12-07)


### Features

* **annotation:** export of the answers on images ([4d16de6](https://github.com/mitchou10/MyHug/commit/4d16de6e5a12cebb4e5898579f4ddbc0e4d52e4e)), closes [#91](https://github.com/mitchou10/MyHug/issues/91)

## [0.37.0](https://github.com/mitchou10/MyHug/compare/v0.36.0...v0.37.0) (2026-12-07)


### Features

* **annotation:** image tasks with geometry ([0fb8ef1](https://github.com/mitchou10/MyHug/commit/0fb8ef1d9301ffcba85241eff2a2a50c087c55f0)), closes [#90](https://github.com/mitchou10/MyHug/issues/90)

## [0.36.0](https://github.com/mitchou10/MyHug/compare/v0.35.0...v0.36.0) (2026-12-07)


### Features

* **annotation:** image tasks of the answer type ([513e242](https://github.com/mitchou10/MyHug/commit/513e242939ca9e4df5ac2a91782e61dc40ea386e)), closes [#89](https://github.com/mitchou10/MyHug/issues/89)

## [0.35.0](https://github.com/mitchou10/MyHug/compare/v0.34.0...v0.35.0) (2026-12-07)


### Features

* **preannotation:** the frontend and the SDK read the API ([c867c75](https://github.com/mitchou10/MyHug/commit/c867c758fb89f26c5ac7b16b5637166e66d999bb)), closes [#85](https://github.com/mitchou10/MyHug/issues/85)

## [0.34.0](https://github.com/mitchou10/MyHug/compare/v0.33.0...v0.34.0) (2026-12-07)


### Features

* **annotation:** review of cells and description of the columns of a table ([abfe44f](https://github.com/mitchou10/MyHug/commit/abfe44f8bcaa3adeacc7619d873829d61acafb59)), closes [#87](https://github.com/mitchou10/MyHug/issues/87) [#88](https://github.com/mitchou10/MyHug/issues/88)
* **preannotation:** proposals, decisions and statistics on the backend ([3a3ac2f](https://github.com/mitchou10/MyHug/commit/3a3ac2fafe6612cc0071aab6974feaca5dee2abf)), closes [#84](https://github.com/mitchou10/MyHug/issues/84)

## [0.33.0](https://github.com/mitchou10/MyHug/compare/v0.32.0...v0.33.0) (2026-12-07)


### Features

* **annotation:** tabular tasks, the schema of a dataset, row labels and regression ([398ae4b](https://github.com/mitchou10/MyHug/commit/398ae4bdb20f8c847a4eae5dc32bc9dbaf7cbecf)), closes [#86](https://github.com/mitchou10/MyHug/issues/86)

## [0.32.0](https://github.com/mitchou10/MyHug/compare/v0.31.0...v0.32.0) (2026-12-07)


### Features

* **annotation:** extract entities and answer questions on a text ([cd748c4](https://github.com/mitchou10/MyHug/commit/cd748c4ec6d34be10285f82730f0e0d2f0c808aa)), closes [#83](https://github.com/mitchou10/MyHug/issues/83)

## [0.31.0](https://github.com/mitchou10/MyHug/compare/v0.30.0...v0.31.0) (2026-12-07)


### Features

* **annotation:** the annotation space reads the API for classification ([4901a96](https://github.com/mitchou10/MyHug/commit/4901a96e0f5874158d21036e56992f64b6b72c8c)), closes [#82](https://github.com/mitchou10/MyHug/issues/82)

## [0.30.0](https://github.com/mitchou10/MyHug/compare/v0.29.1...v0.30.0) (2026-12-07)


### Features

* **helm:** chart to deploy MyHug ([0e0e0ed](https://github.com/mitchou10/MyHug/commit/0e0e0ed3c3a2b2352af889c5107dd95f477f1bc1))


### Bug Fixes

* **frontend:** update cross-spawn to 7.1.2 ([5da47b3](https://github.com/mitchou10/MyHug/commit/5da47b3c43e065301de44051e25812ef7b1a6863))

## [0.29.1](https://github.com/mitchou10/MyHug/compare/v0.29.0...v0.29.1) (2026-12-07)


### Dependencies

* bump the npm group in /frontend with 10 updates ([11a1402](https://github.com/mitchou10/MyHug/commit/11a1402aefd911e542757c70643a1270def7b700))
* bump the python group in /sdk with 2 updates ([ff48c54](https://github.com/mitchou10/MyHug/commit/ff48c54ffe5f5b37d69a10d7266900f619fc575e))
* bump ty from 0.0.109 to 0.0.112 in /backend in the python group ([3b7ac2c](https://github.com/mitchou10/MyHug/commit/3b7ac2c16deae048c7a3d577b52a6f8517e9355f))

## [0.29.1-rc](https://github.com/mitchou10/MyHug/compare/v0.29.0...v0.29.1-rc) (2026-12-06)


### Dependencies

* bump the npm group in /frontend with 10 updates ([e0a989b](https://github.com/mitchou10/MyHug/commit/e0a989b5fa10587fe28b7cafaaf50a8a15868a14))
* bump the python group in /sdk with 2 updates ([0dc6187](https://github.com/mitchou10/MyHug/commit/0dc618756f4cb43fbe9a44c8c53066457ec17080))
* bump ty from 0.0.109 to 0.0.112 in /backend in the python group ([25b30ac](https://github.com/mitchou10/MyHug/commit/25b30acb2288653f8c0f7a0eb51565dfa9df7fd1))

## [0.29.0](https://github.com/mitchou10/MyHug/compare/v0.28.0...v0.29.0) (2026-11-25)


### Features

* **annotation:** tasks, labels and answers of text classification ([558071d](https://github.com/mitchou10/MyHug/commit/558071d8344846a5adf9623da73676a40d32c4ee)), closes [#81](https://github.com/mitchou10/MyHug/issues/81)

## [0.28.0](https://github.com/mitchou10/MyHug/compare/v0.27.0...v0.28.0) (2026-11-25)


### Features

* **worker:** compute the metrics of an evaluation from the predictions ([37d420a](https://github.com/mitchou10/MyHug/commit/37d420ad2c66027c9606b3c49fadce261dc93a0d))

## [0.27.0](https://github.com/mitchou10/MyHug/compare/v0.26.0...v0.27.0) (2026-11-25)


### Features

* **models:** evaluate a model from the predictions that are sent ([73a6398](https://github.com/mitchou10/MyHug/commit/73a6398fafe60b09dd1550feac9f0b9397b9e4e5))

## [0.26.0](https://github.com/mitchou10/MyHug/compare/v0.25.0...v0.26.0) (2026-11-25)


### Features

* **sdk:** evaluations from code ([07885fc](https://github.com/mitchou10/MyHug/commit/07885fcd50865bbb114fb583f9b1bd3dba7c0442))

## [0.25.0](https://github.com/mitchou10/MyHug/compare/v0.24.0...v0.25.0) (2026-11-25)


### Features

* **frontend:** read the evaluations of a model from the API ([5be9a0b](https://github.com/mitchou10/MyHug/commit/5be9a0b216785dda3b4b4e8601cd2299bd5fd2ae))

## [0.24.0](https://github.com/mitchou10/MyHug/compare/v0.23.0...v0.24.0) (2026-11-25)


### Features

* **backend:** store and expose the evaluations of a model ([36181e1](https://github.com/mitchou10/MyHug/commit/36181e18566d4117f220ba90ae170b778e5e825a))

## [0.23.0](https://github.com/mitchou10/MyHug/compare/v0.22.0...v0.23.0) (2026-11-25)


### Features

* **backend:** members of a dataset and its Parquet copy to read by ranges ([df2d0cf](https://github.com/mitchou10/MyHug/commit/df2d0cf835f421112c9fd3a3096762f4451d122c))
* **sdk:** datasets and models from code ([d967fa2](https://github.com/mitchou10/MyHug/commit/d967fa2e69d3c552bfa8b3dbb96c098006ccdd9c))


### Dependencies

* bump node from 22-alpine to 26-alpine in /frontend ([35bd3db](https://github.com/mitchou10/MyHug/commit/35bd3db0adaf88e0f8df4690d6da318bd81ef6a9))
* bump the npm group in /frontend with 15 updates ([38376b6](https://github.com/mitchou10/MyHug/commit/38376b690daab1e00d5ec75196ec6139d6ae229a))

## [0.22.0](https://github.com/mitchou10/MyHug/compare/v0.21.0...v0.22.0) (2026-11-25)


### Features

* **sdk:** add the core of the Python SDK ([aa0a9d6](https://github.com/mitchou10/MyHug/commit/aa0a9d699340f17e73aba10206de1ef595b7cd7d))

## [0.21.0](https://github.com/mitchou10/MyHug/compare/v0.20.0...v0.21.0) (2026-11-25)


### Features

* **backend:** access tokens for programs ([f6a24ab](https://github.com/mitchou10/MyHug/commit/f6a24abdcddd39824cba99bbd4f29a4428581e1e))

## [0.20.0](https://github.com/mitchou10/MyHug/compare/v0.19.0...v0.20.0) (2026-11-25)


### Features

* **infra:** generate the API types from the OpenAPI schema ([d0aa4bf](https://github.com/mitchou10/MyHug/commit/d0aa4bfe546a839504ed65474e4a8350a174af0b))

## [0.19.0](https://github.com/mitchou10/MyHug/compare/v0.18.0...v0.19.0) (2026-11-25)


### Features

* **frontend:** connect the models space to the API ([dce7bb9](https://github.com/mitchou10/MyHug/commit/dce7bb9d72d22369976282d569234da551a8f285))

## [0.18.0](https://github.com/mitchou10/MyHug/compare/v0.17.0...v0.18.0) (2026-11-25)


### Features

* **backend:** serve a model only where it is declared, and relay to try it ([e5d6220](https://github.com/mitchou10/MyHug/commit/e5d6220cec43f58d96a0bf982f4e81aded6c6f6f))

## [0.17.0](https://github.com/mitchou10/MyHug/compare/v0.16.0...v0.17.0) (2026-11-24)


### Features

* **worker:** pin the code of a model version to a commit ([2ed65a3](https://github.com/mitchou10/MyHug/commit/2ed65a3733e3c0ffa6ec919cb5f2d02f3ef4a354))

## [0.16.0](https://github.com/mitchou10/MyHug/compare/v0.15.0...v0.16.0) (2026-11-24)


### Features

* **worker:** fingerprint the files of a model version ([e6675d2](https://github.com/mitchou10/MyHug/commit/e6675d2ec0875ece5820dbe4229377ac1020cb9c))

## [0.15.0](https://github.com/mitchou10/MyHug/compare/v0.14.0...v0.15.0) (2026-11-24)


### Features

* **backend:** upload and download the artifacts of a model, as versions ([ce871d0](https://github.com/mitchou10/MyHug/commit/ce871d0f6405327f65c5092534b5c8c5091bbd2e))

## [0.14.0](https://github.com/mitchou10/MyHug/compare/v0.13.0...v0.14.0) (2026-11-24)


### Features

* **backend:** create, list, read, change, share and delete models ([456996d](https://github.com/mitchou10/MyHug/commit/456996d6e40c719336f4470f8d52b87641c60854))

## [0.13.0](https://github.com/mitchou10/MyHug/compare/v0.12.0...v0.13.0) (2026-11-24)


### Features

* **backend:** talk to MLflow through a registry port ([215ac73](https://github.com/mitchou10/MyHug/commit/215ac7372054f08ac0205cbf6e79d5bf132f9e24))

## [0.12.0](https://github.com/mitchou10/MyHug/compare/v0.11.0...v0.12.0) (2026-11-24)


### Features

* **backend:** add the tables of the models ([ebc79d0](https://github.com/mitchou10/MyHug/commit/ebc79d0a7d50911c3964c3e4be99f5a485f10701))

## [0.11.0](https://github.com/mitchou10/MyHug/compare/v0.10.0...v0.11.0) (2026-11-24)


### Features

* **infra:** add MLflow to the docker compose ([517b39f](https://github.com/mitchou10/MyHug/commit/517b39f2191b741a684ef6b6438b1b72f4937137))

## [0.10.0](https://github.com/mitchou10/MyHug/compare/v0.9.0...v0.10.0) (2026-11-24)


### Features

* **backend:** collect the objects of the storage that nothing points to ([c8c6390](https://github.com/mitchou10/MyHug/commit/c8c63907f98c7eead9f814cf50f52407637f55ac))
* **worker:** convert tabular files to Parquet as a derived cache ([caaaf36](https://github.com/mitchou10/MyHug/commit/caaaf3697fb21d411aa3035f5320cbe89ae7a37e))

## [0.9.0](https://github.com/mitchou10/MyHug/compare/v0.8.1...v0.9.0) (2026-11-24)


### Features

* **backend:** add the tables of the datasets ([035d29a](https://github.com/mitchou10/MyHug/commit/035d29a29782340e97833cbae2ed31b4155eee20))
* **backend:** create, list, read, change and delete datasets, with their files ([1b0fa4d](https://github.com/mitchou10/MyHug/commit/1b0fa4daf04fe818117e18d91c0c9af78f046651))
* **backend:** do not send again a file the dataset already holds ([6b6aa02](https://github.com/mitchou10/MyHug/commit/6b6aa022d33eec3a1d5e96f5aceeb6582e5a736b))
* **backend:** leave the reading of the dataset files to a worker ([b308ccc](https://github.com/mitchou10/MyHug/commit/b308ccc1d98cbd6cecab27d2e834fe31b4c13baa))
* **backend:** read the dataset files in a Celery worker, with Redis ([e01de8e](https://github.com/mitchou10/MyHug/commit/e01de8e569b3a5ba934470f8d94d34bd89238aeb))
* **backend:** upload the files of a dataset in parts, straight to the storage ([765e65b](https://github.com/mitchou10/MyHug/commit/765e65bf8af302e7a1c31003b32b797844af4348))
* **worker:** move the reading of the dataset files to a service of its own ([1fdbbd7](https://github.com/mitchou10/MyHug/commit/1fdbbd747f80e563897e059e1c4c304f8eda9a44))


### Bug Fixes

* **backend:** sign the storage addresses with signature version 4 ([93a27d3](https://github.com/mitchou10/MyHug/commit/93a27d364d1e6c60e1e71663bad3adc9fcedda75))

## [0.8.1](https://github.com/mitchou10/MyHug/compare/v0.8.0...v0.8.1) (2026-11-24)


### Bug Fixes

* **ci:** scan the images by their lowercase name ([bdda22e](https://github.com/mitchou10/MyHug/commit/bdda22eb9e5752a4501ef02da4a06828d6b53211))

## [0.8.0](https://github.com/mitchou10/MyHug/compare/v0.7.0...v0.8.0) (2026-11-24)


### Features

* **collections:** gather datasets and models in collections ([e5a96c1](https://github.com/mitchou10/MyHug/commit/e5a96c1a6bd1398cc122e9093a5a796b24934855))
* **datasets:** link the pre-annotation to the page of its model ([a41e1b6](https://github.com/mitchou10/MyHug/commit/a41e1b6748114de8c259c0cd3c158fea4098ae46))
* **models:** add a space for models, like the one for datasets ([ca9a63e](https://github.com/mitchou10/MyHug/commit/ca9a63ec540500b217594095fc8ba4e190a9c866))
* **models:** evaluate a model with the important metrics of its tasks ([367e94a](https://github.com/mitchou10/MyHug/commit/367e94ae5ab986298c99df541872a06c26d75662))

## [0.7.0](https://github.com/mitchou10/MyHug/compare/v0.6.0...v0.7.0) (2026-11-24)


### Features

* **datasets:** pre-annotate tasks with a model, validated by a human ([5160e7a](https://github.com/mitchou10/MyHug/commit/5160e7a1264d00918f62414009788440eff8e5bf))

## [0.6.0](https://github.com/mitchou10/MyHug/compare/v0.5.0...v0.6.0) (2026-11-24)


### Features

* **datasets:** add annotation tasks for text datasets ([96cc689](https://github.com/mitchou10/MyHug/commit/96cc689e8e1585a78de66e2e3aa29dc84422ae1a))
* **datasets:** add mock datasets and a viewer for each modality ([f4f704c](https://github.com/mitchou10/MyHug/commit/f4f704ceee47df148009318c49f7a7a173b6c6b2))
* **datasets:** add several question-answer pairs per text with highlighted sources ([700319e](https://github.com/mitchou10/MyHug/commit/700319e892efdd0e2ccba6a141f0692195049217))
* **datasets:** add the dataset list and detail pages ([1b9855a](https://github.com/mitchou10/MyHug/commit/1b9855ad45a991af9926ac1d5b27a0e598b4d095))
* **datasets:** allow several labels on classification tasks ([7eb0915](https://github.com/mitchou10/MyHug/commit/7eb0915c347054a864756671f681d9acfe559c88))
* **datasets:** annotate audio ([d72daf2](https://github.com/mitchou10/MyHug/commit/d72daf22dfaca959716a531a43875102b5b16c2e))
* **datasets:** annotate images ([141bd87](https://github.com/mitchou10/MyHug/commit/141bd87cb568eae1d3d7f2c4c85d7e1847063626))
* **datasets:** annotate tabular datasets and add regression tasks ([ec123c4](https://github.com/mitchou10/MyHug/commit/ec123c45a2a4ecea3e76f3bb36bbbc3eff5b3b15))
* **datasets:** annotate time series ([de5ce1b](https://github.com/mitchou10/MyHug/commit/de5ce1bec93d60852c1d6f9f3b2fe1f94f83a334))
* **datasets:** annotate videos ([bbb0a0e](https://github.com/mitchou10/MyHug/commit/bbb0a0eb8337406ece51db464b30d731577f72b8))


### Bug Fixes

* **backend:** satisfy the new type checker ([d195f52](https://github.com/mitchou10/MyHug/commit/d195f5231b5b929f94df910716ed139138ba9b79))
* **datasets:** keep the buttons of the edit modals in view ([bfc68a8](https://github.com/mitchou10/MyHug/commit/bfc68a8be31d104953057ac7d1be5b27532d0ceb))

## [0.5.0](https://github.com/mitchou10/app-starter/compare/v0.4.0...v0.5.0) (2026-11-04)


### Features

* **backend:** add the notifications table ([d9ab94a](https://github.com/mitchou10/app-starter/commit/d9ab94ab0e09bcbf3c9ffb1dfb57cf86a2149245))
* **backend:** let applications emit notifications and users read them ([66a3221](https://github.com/mitchou10/app-starter/commit/66a3221ba447c6fefeab8a79351a25d0e07db4fe))
* **frontend:** add the notifications page and the badge on the avatar ([d4177ad](https://github.com/mitchou10/app-starter/commit/d4177ad0ef7450c28b93ca9413c7e2ef19946120))


### Code Refactoring

* **frontend:** share the API client and the error messages ([0df72b1](https://github.com/mitchou10/app-starter/commit/0df72b1239bf106130c6d9d46967bb3179d6d83b))

## [0.4.0](https://github.com/mitchou10/app-starter/compare/v0.3.0...v0.4.0) (2026-11-04)


### Features

* add a plain user to the Keycloak realm ([dc31a19](https://github.com/mitchou10/app-starter/commit/dc31a19605a02a1cfdd5052f6205e8e2f97f7766))
* **frontend:** add a favicon ([e7a2baa](https://github.com/mitchou10/app-starter/commit/e7a2baa95180bd0696bd337f6088925988e42ed2))
* **frontend:** add the feedback screens, on an in-memory mock ([de0a69d](https://github.com/mitchou10/app-starter/commit/de0a69d101b3df69f41201e0bf13c26d3b6b529d))
* **frontend:** add the layer that talks to the feedback API ([9df20ca](https://github.com/mitchou10/app-starter/commit/9df20ca54fffe08cc6692f225288a666983bef5b))
* **frontend:** open Give feedback with Ctrl+Shift+F and attach the page the user is on ([9a5aa25](https://github.com/mitchou10/app-starter/commit/9a5aa256da576e3b374d967ec0038de03014d93e))
* **frontend:** read and write the feedback through the API ([8415cc5](https://github.com/mitchou10/app-starter/commit/8415cc5da1c95249a14a4ca15de90f155301388c))
* **frontend:** scroll the follow-up on its own and paginate the feedback list ([6bef123](https://github.com/mitchou10/app-starter/commit/6bef1230cb20cd80febcb5d2759d48df1391ec68))


### Code Refactoring

* **frontend:** one feedback page per side, with the list and the detail together ([5ef0d19](https://github.com/mitchou10/app-starter/commit/5ef0d19b7c7e91aa86f79aab8e423746fa825376))


### Dependencies

* **frontend:** add TanStack Query ([a6d188f](https://github.com/mitchou10/app-starter/commit/a6d188f80f4f3c21e5cdedde1f6df5de270cdfc8))
* **frontend:** add the shadcn dialog, textarea, badge, table, label and tabs components ([287fb7a](https://github.com/mitchou10/app-starter/commit/287fb7a2712f9e9bb27ac0c08103e5c23e17a830))

## [0.3.0](https://github.com/mitchou10/app-starter/compare/v0.2.0...v0.3.0) (2026-11-04)


### Features

* **backend:** add the feedback tables with their default types and statuses ([63694c9](https://github.com/mitchou10/app-starter/commit/63694c957c49e57dbeb468c928b58f104870f793))
* **backend:** list, add, change and archive the feedback types and statuses ([0d606e8](https://github.com/mitchou10/app-starter/commit/0d606e83f1bfa16d6102a92c34a66f709b8bc842))
* **backend:** send feedback with screenshots, follow it and list it ([403fe76](https://github.com/mitchou10/app-starter/commit/403fe76386cd1e132d74cd60dd01b8307b0072da))


### Code Refactoring

* **backend:** share the image checks and group the service errors ([f72f28f](https://github.com/mitchou10/app-starter/commit/f72f28f64128911ec4c1049135646c779aa59237))


### Dependencies

* **backend:** measure the code that runs in greenlets ([a9adde6](https://github.com/mitchou10/app-starter/commit/a9adde65b44086a70c6b2ad3f0e806fd1b5b6cc2))

## [0.2.0](https://github.com/mitchou10/app-starter/compare/v0.1.0...v0.2.0) (2026-11-04)


### Features

* **backend:** add PostgreSQL, SQLAlchemy and Alembic migrations ([a867dfb](https://github.com/mitchou10/app-starter/commit/a867dfb0dfe20a3170e8091f9e0917c0e89ba22c))
* **backend:** store the profile photo in RustFS, with its reference in PostgreSQL ([80bf46c](https://github.com/mitchou10/app-starter/commit/80bf46cfc144fa9100dbbf8b40a1faabf2080e62))
* **frontend:** add the profile photo to the settings page and the sidebar ([54dcf0a](https://github.com/mitchou10/app-starter/commit/54dcf0a73f4eec96928e84c6e142b75680b5c602))


### Code Refactoring

* **backend:** use pydantic models for the auth context, sessions and responses ([5c2fcd2](https://github.com/mitchou10/app-starter/commit/5c2fcd26a6f5bf92ba972e4605a3696389cc09c8))

## 0.1.0 (2026-11-04)


### Features

* add backend, frontend and CI/CD template ([783d383](https://github.com/mitchou10/app-starter/commit/783d3831f914fdea519cb2a462cf071618ad5691))
* add OIDC BFF authentication ([e3670a5](https://github.com/mitchou10/app-starter/commit/e3670a59f0cf61c3128638cdd40c077f2ab44d21))
* **frontend:** add a landing page and routing with a protected route ([5a1d868](https://github.com/mitchou10/app-starter/commit/5a1d86898e08721c469cfe7b83b039f975055e50))
* **frontend:** add an app layout with a sidebar and a profile menu ([815716e](https://github.com/mitchou10/app-starter/commit/815716ed119693cb6af6f5e89d831f325a210abb))
* **frontend:** add reusable layout components and a language dropdown ([29218e5](https://github.com/mitchou10/app-starter/commit/29218e50c110838f5b010e2bc49f594aba00ba58))
* rebuild the frontend with React, Tailwind, shadcn/ui and i18next ([401b41c](https://github.com/mitchou10/app-starter/commit/401b41c928190511ae7bb7cd8f2738d9e9f153e8))
* style the Keycloak login page like the frontend ([5e0b488](https://github.com/mitchou10/app-starter/commit/5e0b48809aa4f80dd17dbaa05a7aa1cfb363ed79))


### Bug Fixes

* **frontend:** track src/lib, ignored by the root .gitignore ([cf96985](https://github.com/mitchou10/app-starter/commit/cf969858e403f92e42ce23f1663ccbe8637bbe32))


### Dependencies

* add react-router to the frontend ([ccca7ef](https://github.com/mitchou10/app-starter/commit/ccca7ef1aeb0489d08f59339b7e83df9f9550de9))
* **frontend:** add the shadcn sidebar, dropdown menu and avatar components ([ecb0897](https://github.com/mitchou10/app-starter/commit/ecb0897c78e29422d6455014b38c75d1c6e52ee7))
* replace httpx with httpx2 and bump backend dependencies ([a79c906](https://github.com/mitchou10/app-starter/commit/a79c9060890b384cf05415f4562f577455d09333))
