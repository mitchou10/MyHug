# Changelog

## [0.54.0](https://github.com/mitchou10/MyHug/compare/backend-v0.53.0...backend-v0.54.0) (2026-12-11)


### Features

* **models:** a judge of pairs and a rating are measured, the texts a model writes are not ([a59478d](https://github.com/mitchou10/MyHug/commit/a59478d61d0b42cbebeaa64519d5a9be96a3dd5c))
* **models:** a model can declare the new tasks and say it makes an image, a sound or a video ([89c0836](https://github.com/mitchou10/MyHug/commit/89c0836a2015fa7ce70a9f07460b3eafe0ede80f))
* **models:** a version says which annotation it was trained on, and the annotation lists them ([d4af1f9](https://github.com/mitchou10/MyHug/commit/d4af1f9476c1d0ed6aade8b9f62adc2c0532bcc9))


### Bug Fixes

* **backend:** the openapi file does not hold the version of a release, stale at each one ([#327](https://github.com/mitchou10/MyHug/issues/327)) ([19a1d9d](https://github.com/mitchou10/MyHug/commit/19a1d9d7e3aab39fae6ef2dba2a699ce90d08696))

## [0.53.0](https://github.com/mitchou10/MyHug/compare/backend-v0.52.0...backend-v0.53.0) (2026-12-11)


### Features

* **backend:** a preference task, a prompt and two outputs, which one is better ([5cb55f2](https://github.com/mitchou10/MyHug/commit/5cb55f2151015a26bb4f3a0860f268cc964e7c46))


### Bug Fixes

* **backend:** lint, types and the openapi version of the preference task ([393bcd1](https://github.com/mitchou10/MyHug/commit/393bcd147433bbdda3827251582537966e42b9ad))

## [0.52.0](https://github.com/mitchou10/MyHug/compare/backend-v0.51.0...backend-v0.52.0) (2026-12-10)


### Features

* **annotation:** text to text, write or correct the text a row should give, on the backend ([1b1a04a](https://github.com/mitchou10/MyHug/commit/1b1a04ae2ec0e762aaeb0a0e8fb74aeaa5d18f72))

## [0.51.0](https://github.com/mitchou10/MyHug/compare/backend-v0.50.0...backend-v0.51.0) (2026-12-10)


### Features

* **annotation:** rate an image, a sound, a video or a series, on the backend ([8484cae](https://github.com/mitchou10/MyHug/commit/8484cae098d246b1d282513fe74c378a46066c18))
* **annotations:** list every task of every dataset the person can see ([62f12f8](https://github.com/mitchou10/MyHug/commit/62f12f8fe109ca4ce988b2ce74e74beae1039afe))

## [0.50.0](https://github.com/mitchou10/MyHug/compare/backend-v0.49.0...backend-v0.50.0) (2026-12-10)


### Features

* **collections:** add, remove, reorder and annotate the items of a collection ([1f20510](https://github.com/mitchou10/MyHug/commit/1f20510b449977b5808136461f37b040c0d71f1a)), closes [#213](https://github.com/mitchou10/MyHug/issues/213)
* **collections:** create, list, read, edit and delete a collection ([71483e0](https://github.com/mitchou10/MyHug/commit/71483e0af6c2c12a6355e9b066bf38a1f1b3355b)), closes [#212](https://github.com/mitchou10/MyHug/issues/212)
* **collections:** like a collection and sort the list by likes ([a649917](https://github.com/mitchou10/MyHug/commit/a649917bdff1d07d3de53a14c98fabb1fe295388)), closes [#214](https://github.com/mitchou10/MyHug/issues/214)
* **collections:** the frontend uses the API and drops the in-memory store ([ae775f7](https://github.com/mitchou10/MyHug/commit/ae775f7723b002368bd9da09ee3dc73b45dcc2e2)), closes [#215](https://github.com/mitchou10/MyHug/issues/215)

## [0.49.0](https://github.com/mitchou10/MyHug/compare/backend-v0.48.0...backend-v0.49.0) (2026-12-10)


### Features

* **inference:** a call to a model waits in a queue and a runtime takes it ([b27cf4a](https://github.com/mitchou10/MyHug/commit/b27cf4aef82b52d6b0e396a98022ecbfcb83fa04)), closes [#270](https://github.com/mitchou10/MyHug/issues/270)
* **inference:** privacy, limits and trust of a model that takes calls ([d5a8518](https://github.com/mitchou10/MyHug/commit/d5a8518b3a5e65f4a94377a56c76eb4c81e39113)), closes [#274](https://github.com/mitchou10/MyHug/issues/274)
* **models:** show a model online and try it through the queue ([ce975d6](https://github.com/mitchou10/MyHug/commit/ce975d63b545e05d2a7e29f5ed4ac5458699e01e)), closes [#273](https://github.com/mitchou10/MyHug/issues/273)

## [0.48.0](https://github.com/mitchou10/MyHug/compare/backend-v0.47.0...backend-v0.48.0) (2026-12-09)


### Features

* **models:** a model says it is there and which versions it serves ([16e8acb](https://github.com/mitchou10/MyHug/commit/16e8acbe6bdf42d86bf3ccc1cbe46f1d463548b3)), closes [#269](https://github.com/mitchou10/MyHug/issues/269)
* **models:** aliases of a version (latest, production) ([66d20a5](https://github.com/mitchou10/MyHug/commit/66d20a554b6322c81c350a10b20075bed8ba804e)), closes [#271](https://github.com/mitchou10/MyHug/issues/271)

## [0.47.0](https://github.com/mitchou10/MyHug/compare/backend-v0.46.0...backend-v0.47.0) (2026-12-09)


### Features

* **models:** a version says its input, its output and its parameters ([fc8e668](https://github.com/mitchou10/MyHug/commit/fc8e668595998c84e274ad0aa04b4938911353a3))
* **models:** a version says which datasets it was trained on ([f3d839a](https://github.com/mitchou10/MyHug/commit/f3d839acb5d5e6ad7b6ed1af4542944e5ab435d9)), closes [#198](https://github.com/mitchou10/MyHug/issues/198)
* **models:** register the metrics of a version and give it a headline ([9171896](https://github.com/mitchou10/MyHug/commit/9171896c097b2b77115dea79bd0b7da710c49167)), closes [#199](https://github.com/mitchou10/MyHug/issues/199)

## [0.46.0](https://github.com/mitchou10/MyHug/compare/backend-v0.45.0...backend-v0.46.0) (2026-12-09)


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

## [0.45.0](https://github.com/mitchou10/MyHug/compare/backend-v0.44.2...backend-v0.45.0) (2026-12-08)


### Features

* show the version of the backend and of the frontend in the profile ([dd25b3f](https://github.com/mitchou10/MyHug/commit/dd25b3fcbabb22d27eb5a2d4e990ccbef6a6e414))

## [0.44.2](https://github.com/mitchou10/MyHug/compare/backend-v0.44.1...backend-v0.44.2) (2026-12-08)


### Dependencies

* run on Python 3.15 ([e4eb60e](https://github.com/mitchou10/MyHug/commit/e4eb60e03616eaa5353112a74a67b31ba7d51812))

## [0.44.1](https://github.com/mitchou10/MyHug/compare/backend-v0.44.0...backend-v0.44.1) (2026-12-08)


### Code Refactoring

* **models:** remove MLflow, the platform keeps its models itself ([5eaf687](https://github.com/mitchou10/MyHug/commit/5eaf687f9821e1bd5710a1961692e836165f355d)), closes [#196](https://github.com/mitchou10/MyHug/issues/196)

## [0.44.0](https://github.com/mitchou10/MyHug/compare/backend-v0.43.0...backend-v0.44.0) (2026-12-08)


### Features

* **preannotation:** proposals for time series ([dc28b01](https://github.com/mitchou10/MyHug/commit/dc28b018d2e26d5df1f4213cf845c2346eb10d2b)), closes [#187](https://github.com/mitchou10/MyHug/issues/187)

## [0.43.0](https://github.com/mitchou10/MyHug/compare/backend-v0.42.0...backend-v0.43.0) (2026-12-08)


### Features

* **preannotation:** proposals for the tracking of objects in a video ([f37c8a7](https://github.com/mitchou10/MyHug/commit/f37c8a7745cf3c6a6b360397643ce38f1c1be502)), closes [#186](https://github.com/mitchou10/MyHug/issues/186)

## [0.42.0](https://github.com/mitchou10/MyHug/compare/backend-v0.41.0...backend-v0.42.0) (2026-12-08)


### Features

* **preannotation:** interactive proposals of a shape from a click or a box ([4f0956a](https://github.com/mitchou10/MyHug/commit/4f0956a815158179fdad688080474ab5a66e422d)), closes [#171](https://github.com/mitchou10/MyHug/issues/171)

## [0.41.0](https://github.com/mitchou10/MyHug/compare/backend-v0.40.0...backend-v0.41.0) (2026-12-08)


### Features

* **preannotation:** proposals for sounds and videos ([4093a9f](https://github.com/mitchou10/MyHug/commit/4093a9fa7369247bd23abb78c2fd4e56238eb21d)), closes [#174](https://github.com/mitchou10/MyHug/issues/174)

## [0.40.0](https://github.com/mitchou10/MyHug/compare/backend-v0.39.0...backend-v0.40.0) (2026-12-08)


### Features

* **preannotation:** proposals for the description of the columns of a table ([b8a5d06](https://github.com/mitchou10/MyHug/commit/b8a5d0676311b03d4ecde4bfe7e9b8ffd49b54b6)), closes [#173](https://github.com/mitchou10/MyHug/issues/173)

## [0.39.0](https://github.com/mitchou10/MyHug/compare/backend-v0.38.0...backend-v0.39.0) (2026-12-08)


### Features

* **preannotation:** a threshold of confidence and the review ordered by confidence ([d019bc4](https://github.com/mitchou10/MyHug/commit/d019bc44de6a2d001264de1097f9e6ab678cfa8f)), closes [#172](https://github.com/mitchou10/MyHug/issues/172)

## [0.38.0](https://github.com/mitchou10/MyHug/compare/backend-v0.37.0...backend-v0.38.0) (2026-12-08)


### Features

* **preannotation:** proposals of shapes and points for images ([acf684e](https://github.com/mitchou10/MyHug/commit/acf684efa04c0dfccaa9f41f243b5e9d89201bb1)), closes [#169](https://github.com/mitchou10/MyHug/issues/169)

## [0.37.0](https://github.com/mitchou10/MyHug/compare/backend-v0.36.0...backend-v0.37.0) (2026-12-08)


### Features

* **preannotation:** proposals for images with a simple output ([b22f23a](https://github.com/mitchou10/MyHug/commit/b22f23a6b95c0d41521ce5fae5cec4476ddac48d)), closes [#167](https://github.com/mitchou10/MyHug/issues/167)

## [0.36.0](https://github.com/mitchou10/MyHug/compare/backend-v0.35.0...backend-v0.36.0) (2026-12-08)


### Features

* **preannotation:** privacy, limits and trust of a preannotator ([3ececb3](https://github.com/mitchou10/MyHug/commit/3ececb3169b784ace038984578af5415e0da9655))

## [0.35.0](https://github.com/mitchou10/MyHug/compare/backend-v0.34.0...backend-v0.35.0) (2026-12-08)


### Features

* **preannotation:** choose a preannotator and follow its run in the annotation space ([7accb18](https://github.com/mitchou10/MyHug/commit/7accb18c2a98edc218a7f46a4e7c222fad42207b))

## [0.34.0](https://github.com/mitchou10/MyHug/compare/backend-v0.33.1...backend-v0.34.0) (2026-12-08)


### Features

* **preannotation:** a queue of work that a registered preannotator takes ([4043110](https://github.com/mitchou10/MyHug/commit/40431100bcb0559971253f0a6b62947bc4f60837))

## [0.33.1](https://github.com/mitchou10/MyHug/compare/backend-v0.33.0...backend-v0.33.1) (2026-12-08)


### Bug Fixes

* **docker:** take the Debian security fixes in the runtime images ([df64d1f](https://github.com/mitchou10/MyHug/commit/df64d1f8d3dffb3553fe0d1c85160322226b243a))

## [0.33.0](https://github.com/mitchou10/MyHug/compare/backend-v0.32.0...backend-v0.33.0) (2026-12-08)


### Features

* **preannotation:** registry of preannotators that say what they can do ([776ae15](https://github.com/mitchou10/MyHug/commit/776ae15902de58e6510d68e59eb6d4c7a86e9fc4))

## [0.32.0](https://github.com/mitchou10/MyHug/compare/backend-v0.31.0...backend-v0.32.0) (2026-12-08)


### Features

* **annotation:** object tracking in video ([e0a1119](https://github.com/mitchou10/MyHug/commit/e0a1119c07b1e565d4c336934709516a844154c0))

## [0.31.0](https://github.com/mitchou10/MyHug/compare/backend-v0.30.0...backend-v0.31.0) (2026-12-08)


### Features

* **annotation:** agreement between annotators, review of disagreements and consensus ([bcc55d9](https://github.com/mitchou10/MyHug/commit/bcc55d906edd46d16936c9458c1a33d53af15744))

## [0.30.0](https://github.com/mitchou10/MyHug/compare/backend-v0.29.0...backend-v0.30.0) (2026-12-08)


### Features

* **annotation:** regions and tracks on sounds, videos and series ([4c7ad10](https://github.com/mitchou10/MyHug/commit/4c7ad1041aac21353869e5b109d53b969a828f21)), closes [#94](https://github.com/mitchou10/MyHug/issues/94)


### Dependencies

* bump the python group in /backend with 5 updates ([56d3c02](https://github.com/mitchou10/MyHug/commit/56d3c02852dce44195d051d0ea4f58f007f26455))

## [0.29.0](https://github.com/mitchou10/MyHug/compare/backend-v0.28.0...backend-v0.29.0) (2026-12-07)


### Features

* **annotation:** audio, video and time series tasks of the answer type ([fea50c0](https://github.com/mitchou10/MyHug/commit/fea50c0c3145b87920f6c5d4043bcb444a105925)), closes [#93](https://github.com/mitchou10/MyHug/issues/93)

## [0.28.0](https://github.com/mitchou10/MyHug/compare/backend-v0.27.0...backend-v0.28.0) (2026-12-07)


### Features

* **annotation:** preparation of sounds, videos and series ([72338f0](https://github.com/mitchou10/MyHug/commit/72338f0b2ad55aaecd9df2e6084f3da28776a5a2)), closes [#92](https://github.com/mitchou10/MyHug/issues/92)

## [0.27.0](https://github.com/mitchou10/MyHug/compare/backend-v0.26.0...backend-v0.27.0) (2026-12-07)


### Features

* **annotation:** export of the answers on images ([4d16de6](https://github.com/mitchou10/MyHug/commit/4d16de6e5a12cebb4e5898579f4ddbc0e4d52e4e)), closes [#91](https://github.com/mitchou10/MyHug/issues/91)

## [0.26.0](https://github.com/mitchou10/MyHug/compare/backend-v0.25.0...backend-v0.26.0) (2026-12-07)


### Features

* **annotation:** image tasks with geometry ([0fb8ef1](https://github.com/mitchou10/MyHug/commit/0fb8ef1d9301ffcba85241eff2a2a50c087c55f0)), closes [#90](https://github.com/mitchou10/MyHug/issues/90)

## [0.25.0](https://github.com/mitchou10/MyHug/compare/backend-v0.24.0...backend-v0.25.0) (2026-12-07)


### Features

* **annotation:** image tasks of the answer type ([513e242](https://github.com/mitchou10/MyHug/commit/513e242939ca9e4df5ac2a91782e61dc40ea386e)), closes [#89](https://github.com/mitchou10/MyHug/issues/89)

## [0.24.0](https://github.com/mitchou10/MyHug/compare/backend-v0.23.0...backend-v0.24.0) (2026-12-07)


### Features

* **annotation:** review of cells and description of the columns of a table ([abfe44f](https://github.com/mitchou10/MyHug/commit/abfe44f8bcaa3adeacc7619d873829d61acafb59)), closes [#87](https://github.com/mitchou10/MyHug/issues/87) [#88](https://github.com/mitchou10/MyHug/issues/88)
* **preannotation:** proposals, decisions and statistics on the backend ([3a3ac2f](https://github.com/mitchou10/MyHug/commit/3a3ac2fafe6612cc0071aab6974feaca5dee2abf)), closes [#84](https://github.com/mitchou10/MyHug/issues/84)

## [0.23.0](https://github.com/mitchou10/MyHug/compare/backend-v0.22.0...backend-v0.23.0) (2026-12-07)


### Features

* **annotation:** tabular tasks, the schema of a dataset, row labels and regression ([398ae4b](https://github.com/mitchou10/MyHug/commit/398ae4bdb20f8c847a4eae5dc32bc9dbaf7cbecf)), closes [#86](https://github.com/mitchou10/MyHug/issues/86)

## [0.22.0](https://github.com/mitchou10/MyHug/compare/backend-v0.21.1...backend-v0.22.0) (2026-12-07)


### Features

* **annotation:** extract entities and answer questions on a text ([cd748c4](https://github.com/mitchou10/MyHug/commit/cd748c4ec6d34be10285f82730f0e0d2f0c808aa)), closes [#83](https://github.com/mitchou10/MyHug/issues/83)

## [0.21.1](https://github.com/mitchou10/MyHug/compare/backend-v0.21.0...backend-v0.21.1) (2026-12-07)


### Dependencies

* bump ty from 0.0.109 to 0.0.112 in /backend in the python group ([3b7ac2c](https://github.com/mitchou10/MyHug/commit/3b7ac2c16deae048c7a3d577b52a6f8517e9355f))

## [0.21.1-rc](https://github.com/mitchou10/MyHug/compare/backend-v0.21.0...backend-v0.21.1-rc) (2026-12-06)


### Dependencies

* bump ty from 0.0.109 to 0.0.112 in /backend in the python group ([25b30ac](https://github.com/mitchou10/MyHug/commit/25b30acb2288653f8c0f7a0eb51565dfa9df7fd1))

## [0.21.0](https://github.com/mitchou10/MyHug/compare/backend-v0.20.0...backend-v0.21.0) (2026-11-25)


### Features

* **annotation:** tasks, labels and answers of text classification ([558071d](https://github.com/mitchou10/MyHug/commit/558071d8344846a5adf9623da73676a40d32c4ee)), closes [#81](https://github.com/mitchou10/MyHug/issues/81)

## [0.20.0](https://github.com/mitchou10/MyHug/compare/backend-v0.19.0...backend-v0.20.0) (2026-11-25)


### Features

* **worker:** compute the metrics of an evaluation from the predictions ([37d420a](https://github.com/mitchou10/MyHug/commit/37d420ad2c66027c9606b3c49fadce261dc93a0d))

## [0.19.0](https://github.com/mitchou10/MyHug/compare/backend-v0.18.0...backend-v0.19.0) (2026-11-25)


### Features

* **models:** evaluate a model from the predictions that are sent ([73a6398](https://github.com/mitchou10/MyHug/commit/73a6398fafe60b09dd1550feac9f0b9397b9e4e5))

## [0.18.0](https://github.com/mitchou10/MyHug/compare/backend-v0.17.0...backend-v0.18.0) (2026-11-25)


### Features

* **backend:** store and expose the evaluations of a model ([36181e1](https://github.com/mitchou10/MyHug/commit/36181e18566d4117f220ba90ae170b778e5e825a))

## [0.17.0](https://github.com/mitchou10/MyHug/compare/backend-v0.16.0...backend-v0.17.0) (2026-11-25)


### Features

* **backend:** members of a dataset and its Parquet copy to read by ranges ([df2d0cf](https://github.com/mitchou10/MyHug/commit/df2d0cf835f421112c9fd3a3096762f4451d122c))

## [0.16.0](https://github.com/mitchou10/MyHug/compare/backend-v0.15.0...backend-v0.16.0) (2026-11-25)


### Features

* **backend:** access tokens for programs ([f6a24ab](https://github.com/mitchou10/MyHug/commit/f6a24abdcddd39824cba99bbd4f29a4428581e1e))

## [0.15.0](https://github.com/mitchou10/MyHug/compare/backend-v0.14.0...backend-v0.15.0) (2026-11-25)


### Features

* **infra:** generate the API types from the OpenAPI schema ([d0aa4bf](https://github.com/mitchou10/MyHug/commit/d0aa4bfe546a839504ed65474e4a8350a174af0b))

## [0.14.0](https://github.com/mitchou10/MyHug/compare/backend-v0.13.0...backend-v0.14.0) (2026-11-25)


### Features

* **backend:** serve a model only where it is declared, and relay to try it ([e5d6220](https://github.com/mitchou10/MyHug/commit/e5d6220cec43f58d96a0bf982f4e81aded6c6f6f))

## [0.13.0](https://github.com/mitchou10/MyHug/compare/backend-v0.12.0...backend-v0.13.0) (2026-11-24)


### Features

* **worker:** pin the code of a model version to a commit ([2ed65a3](https://github.com/mitchou10/MyHug/commit/2ed65a3733e3c0ffa6ec919cb5f2d02f3ef4a354))

## [0.12.0](https://github.com/mitchou10/MyHug/compare/backend-v0.11.0...backend-v0.12.0) (2026-11-24)


### Features

* **worker:** fingerprint the files of a model version ([e6675d2](https://github.com/mitchou10/MyHug/commit/e6675d2ec0875ece5820dbe4229377ac1020cb9c))

## [0.11.0](https://github.com/mitchou10/MyHug/compare/backend-v0.10.0...backend-v0.11.0) (2026-11-24)


### Features

* **backend:** upload and download the artifacts of a model, as versions ([ce871d0](https://github.com/mitchou10/MyHug/commit/ce871d0f6405327f65c5092534b5c8c5091bbd2e))

## [0.10.0](https://github.com/mitchou10/MyHug/compare/backend-v0.9.0...backend-v0.10.0) (2026-11-24)


### Features

* **backend:** create, list, read, change, share and delete models ([456996d](https://github.com/mitchou10/MyHug/commit/456996d6e40c719336f4470f8d52b87641c60854))

## [0.9.0](https://github.com/mitchou10/MyHug/compare/backend-v0.8.0...backend-v0.9.0) (2026-11-24)


### Features

* **backend:** talk to MLflow through a registry port ([215ac73](https://github.com/mitchou10/MyHug/commit/215ac7372054f08ac0205cbf6e79d5bf132f9e24))

## [0.8.0](https://github.com/mitchou10/MyHug/compare/backend-v0.7.0...backend-v0.8.0) (2026-11-24)


### Features

* **backend:** add the tables of the models ([ebc79d0](https://github.com/mitchou10/MyHug/commit/ebc79d0a7d50911c3964c3e4be99f5a485f10701))

## [0.7.0](https://github.com/mitchou10/MyHug/compare/backend-v0.6.0...backend-v0.7.0) (2026-11-24)


### Features

* **infra:** add MLflow to the docker compose ([517b39f](https://github.com/mitchou10/MyHug/commit/517b39f2191b741a684ef6b6438b1b72f4937137))

## [0.6.0](https://github.com/mitchou10/MyHug/compare/backend-v0.5.0...backend-v0.6.0) (2026-11-24)


### Features

* **backend:** collect the objects of the storage that nothing points to ([c8c6390](https://github.com/mitchou10/MyHug/commit/c8c63907f98c7eead9f814cf50f52407637f55ac))
* **worker:** convert tabular files to Parquet as a derived cache ([caaaf36](https://github.com/mitchou10/MyHug/commit/caaaf3697fb21d411aa3035f5320cbe89ae7a37e))

## [0.5.0](https://github.com/mitchou10/MyHug/compare/backend-v0.4.1...backend-v0.5.0) (2026-11-24)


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

## [0.4.1](https://github.com/mitchou10/MyHug/compare/backend-v0.4.0...backend-v0.4.1) (2026-11-24)


### Bug Fixes

* **backend:** satisfy the new type checker ([d195f52](https://github.com/mitchou10/MyHug/commit/d195f5231b5b929f94df910716ed139138ba9b79))

## [0.4.0](https://github.com/mitchou10/app-starter/compare/backend-v0.3.0...backend-v0.4.0) (2026-11-04)


### Features

* **backend:** add the notifications table ([d9ab94a](https://github.com/mitchou10/app-starter/commit/d9ab94ab0e09bcbf3c9ffb1dfb57cf86a2149245))
* **backend:** let applications emit notifications and users read them ([66a3221](https://github.com/mitchou10/app-starter/commit/66a3221ba447c6fefeab8a79351a25d0e07db4fe))

## [0.3.0](https://github.com/mitchou10/app-starter/compare/backend-v0.2.0...backend-v0.3.0) (2026-11-04)


### Features

* **backend:** add the feedback tables with their default types and statuses ([63694c9](https://github.com/mitchou10/app-starter/commit/63694c957c49e57dbeb468c928b58f104870f793))
* **backend:** list, add, change and archive the feedback types and statuses ([0d606e8](https://github.com/mitchou10/app-starter/commit/0d606e83f1bfa16d6102a92c34a66f709b8bc842))
* **backend:** send feedback with screenshots, follow it and list it ([403fe76](https://github.com/mitchou10/app-starter/commit/403fe76386cd1e132d74cd60dd01b8307b0072da))


### Code Refactoring

* **backend:** share the image checks and group the service errors ([f72f28f](https://github.com/mitchou10/app-starter/commit/f72f28f64128911ec4c1049135646c779aa59237))


### Dependencies

* **backend:** measure the code that runs in greenlets ([a9adde6](https://github.com/mitchou10/app-starter/commit/a9adde65b44086a70c6b2ad3f0e806fd1b5b6cc2))

## [0.2.0](https://github.com/mitchou10/app-starter/compare/backend-v0.1.0...backend-v0.2.0) (2026-11-04)


### Features

* **backend:** add PostgreSQL, SQLAlchemy and Alembic migrations ([a867dfb](https://github.com/mitchou10/app-starter/commit/a867dfb0dfe20a3170e8091f9e0917c0e89ba22c))
* **backend:** store the profile photo in RustFS, with its reference in PostgreSQL ([80bf46c](https://github.com/mitchou10/app-starter/commit/80bf46cfc144fa9100dbbf8b40a1faabf2080e62))


### Code Refactoring

* **backend:** use pydantic models for the auth context, sessions and responses ([5c2fcd2](https://github.com/mitchou10/app-starter/commit/5c2fcd26a6f5bf92ba972e4605a3696389cc09c8))

## 0.1.0 (2026-11-04)


### Features

* add backend, frontend and CI/CD template ([783d383](https://github.com/mitchou10/app-starter/commit/783d3831f914fdea519cb2a462cf071618ad5691))
* add OIDC BFF authentication ([e3670a5](https://github.com/mitchou10/app-starter/commit/e3670a59f0cf61c3128638cdd40c077f2ab44d21))


### Dependencies

* replace httpx with httpx2 and bump backend dependencies ([a79c906](https://github.com/mitchou10/app-starter/commit/a79c9060890b384cf05415f4562f577455d09333))
