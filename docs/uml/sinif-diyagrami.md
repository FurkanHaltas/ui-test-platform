# Test Motoru — Sınıf Diyagramı

GitHub ve VS Code (Markdown Preview Mermaid eklentisi) bu diyagramı doğrudan çizer.
PNG/SVG için: https://mermaid.live adresine kodu yapıştırıp dışa aktarın.

```mermaid
classDiagram
    direction LR

    %% ---------- dsl.py ----------
    class TestHeader {
        <<Pydantic>>
        +str name
        +str baseUrl
        +int timeout = 60000
        +int stepTimeout = 10000
        +str testIdAttribute = "data-testid"
        +bool failOnPageErrors = false
        +int retries = 0
        +list? data
        +list steps
    }
    class LocatorSpec {
        <<Pydantic>>
        +str? role
        +str? name
        +str? label
        +str? testId
        +str? text
        +str? css
        +int? timeout
        +check_exactly_one_locator()
    }
    class ValueLocatorSpec {
        <<Pydantic>>
        +str value
    }
    class StepSpec {
        +int number
        +str kind
        +StrOrLocator args
    }
    class TestDefinition {
        +str name
        +str base_url
        +int timeout
        +int step_timeout
        +str test_id_attribute
        +str source
        +bool fail_on_page_errors
        +int retries
        +list data
        +dict? data_row
        +list~StepSpec~ steps
        +expand_rows() list~TestDefinition~
    }
    class DslError {
        <<Exception>>
        +str source
        +list~str~ errors
    }

    LocatorSpec <|-- ValueLocatorSpec
    TestDefinition "1" *-- "1..*" StepSpec
    StepSpec --> LocatorSpec : args
    TestHeader ..> TestDefinition : doğrulanınca dönüşür

    %% ---------- steps.py (Command pattern) ----------
    class Step {
        <<abstract>>
        +int number
        +int? timeout
        +str kind
        +execute(page, timeout) str?
        +describe() str
        +evidence() dict
    }
    class GotoStep { +str url }
    class ClickStep { +LocatorSpec spec }
    class FillStep { +ValueLocatorSpec spec }
    class ExpectVisibleStep { +LocatorSpec spec }
    class ExpectTextStep { +ValueLocatorSpec spec }
    class ExpectUrlStep { +str url }
    class ScreenshotStep { +Path path }
    class ExpectScreenshotStep {
        +str name
        +Path baseline
        +bool update
        +evidence() dict
    }
    class visual {
        <<module>>
        +compare_images(baseline, actual, diff_out) VisualDiff
    }

    Step <|-- GotoStep
    Step <|-- ClickStep
    Step <|-- FillStep
    Step <|-- ExpectVisibleStep
    Step <|-- ExpectTextStep
    Step <|-- ExpectUrlStep
    Step <|-- ScreenshotStep
    Step <|-- ExpectScreenshotStep
    ExpectScreenshotStep ..> visual
    StepSpec ..> Step : build_steps()

    %% ---------- locators.py ----------
    class locators {
        <<module>>
        +build_locator(page, spec) Locator
        +describe_locator(spec) str
    }
    ClickStep ..> locators
    FillStep ..> locators
    ExpectVisibleStep ..> locators
    ExpectTextStep ..> locators

    %% ---------- results.py ----------
    class RunResult {
        <<Pydantic>>
        +str run_id
        +str test_name
        +str source
        +str base_url
        +str status
        +datetime started_at
        +datetime finished_at
        +int duration_ms
        +str? error
        +str? trace
        +int attempt
        +bool flaky
        +list~PageError~ page_errors
        +list~RunResult~ previous_attempts
        +list~RunResult~ rows
        +dict? data_row
        +list~StepResult~ steps
        +save_json(path)
        +load_json(path) RunResult
    }
    class StepResult {
        <<Pydantic>>
        +int number
        +str kind
        +str description
        +str status
        +int duration_ms
        +str? error
        +str? screenshot
        +str? note
        +str? baseline
        +str? diff
    }
    class PageError {
        <<Pydantic>>
        +str kind
        +str message
        +str? url
        +int? step
        +int count
    }
    RunResult "1" *-- "0..*" StepResult
    RunResult "1" *-- "0..*" PageError
    RunResult "1" o-- "0..*" RunResult : önceki denemeler / veri satırları

    %% ---------- runner.py & cli.py ----------
    class runner {
        <<module>>
        +run_tests(tests, ...) list~RunResult~
        +run_data_driven(browser, test) RunResult
        +run_with_retries(browser, test) RunResult
        +run_test(browser, test, attempt) RunResult
    }
    class PageErrorCollector {
        +list~PageError~ errors
        +int? step
        -_on_console(msg)
        -_on_exception(error)
        -_on_response(response)
        -_on_request_failed(request)
    }
    class recorder {
        <<module>>
        +record(url, channel) str
        +convert_codegen(source, base_url) ConversionResult
    }
    runner ..> PageErrorCollector : her koşuda
    PageErrorCollector ..> PageError : üretir
    recorder ..> TestDefinition : parse_test ile doğrular
    class cli {
        <<module>>
        +main(argv) int
    }
    cli ..> TestDefinition : load_test()
    cli ..> runner
    cli ..> recorder : record / convert
    runner ..> Step : execute()
    runner ..> RunResult : üretir
```

## Okuma notları
- **Command deseni:** `Step` soyut komuttur. Her alt sınıf tek bir YAML adım tipini temsil eder. `runner` sadece `Step` arayüzünü bilir.
- **İki model katmanı:** Pydantic modelleri (`TestHeader`, `LocatorSpec`) YAML'ı **doğrular**. `TestDefinition`/`StepSpec` doğrulanmış, temiz veridir. `Step` nesneleri ise bu veriyi tarayıcıda **uygular**.
- **Bonuslar:** `PageErrorCollector` (B1, sayfa hataları), `run_with_retries` + `RunResult.previous_attempts/flaky` (B2), `expand_rows` + `run_data_driven` + `RunResult.rows` (B3), `recorder` (B4). `RunResult`'ın kendisini içermesi (önceki denemeler, veri satırları) aynı modelin iç içe kullanımıdır.
- `?` işareti alanın boş (`None`) olabileceğini gösterir.
- `StrOrLocator`: `StepSpec.args` ya düz metindir (`goto`, `expectUrl`, `screenshot`) ya da `LocatorSpec`/`ValueLocatorSpec`'tir (diğer adımlar).

## Rapor görünümü: iki parçaya bölünmüş hali

Yukarıdaki tam diyagram A4 sayfada okunamayacak kadar geniş olduğu için raporda iki odaklı parça kullanılır.

### (a) Test tanım dili ve adım komutları (Command deseni)

```mermaid
classDiagram
    direction TB
    class TestHeader {
        <<Pydantic>>
        +name, baseUrl
        +timeout, stepTimeout
        +retries, failOnPageErrors
        +data, steps
    }
    class TestDefinition {
        +name, base_url
        +list~StepSpec~ steps
        +list data
        +expand_rows() list~TestDefinition~
    }
    class StepSpec {
        +int number
        +str kind
        +args
    }
    class LocatorSpec {
        <<Pydantic>>
        +role, name, label
        +testId, text, css
        +check_exactly_one_locator()
    }
    class ValueLocatorSpec {
        <<Pydantic>>
        +str value
    }
    class Step {
        <<abstract>>
        +int number
        +execute(page, timeout)
        +describe() str
        +evidence() dict
    }
    class GotoStep
    class ClickStep
    class FillStep
    class ExpectVisibleStep
    class ExpectTextStep
    class ExpectUrlStep
    class ScreenshotStep
    class ExpectScreenshotStep {
        +baseline
        +evidence() dict
    }
    TestHeader ..> TestDefinition : doğrulanınca
    TestDefinition "1" *-- "1..*" StepSpec
    StepSpec --> LocatorSpec : args
    LocatorSpec <|-- ValueLocatorSpec
    StepSpec ..> Step : build_steps()
    Step <|-- GotoStep
    Step <|-- ClickStep
    Step <|-- FillStep
    Step <|-- ExpectVisibleStep
    Step <|-- ExpectTextStep
    Step <|-- ExpectUrlStep
    Step <|-- ScreenshotStep
    Step <|-- ExpectScreenshotStep
```

### (b) Koşturma, sonuç modeli ve yardımcı modüller

```mermaid
classDiagram
    direction LR
    class runner {
        <<module>>
        +run_tests(tests) list~RunResult~
        +run_data_driven(test) RunResult
        +run_with_retries(test) RunResult
        +run_test(test, attempt) RunResult
    }
    class PageErrorCollector {
        +list~PageError~ errors
        +int step
    }
    class RunResult {
        <<Pydantic>>
        +status, error, trace
        +attempt, flaky
        +list~StepResult~ steps
        +list~PageError~ page_errors
        +list~RunResult~ previous_attempts
        +list~RunResult~ rows
        +save_json(path)
    }
    class StepResult {
        <<Pydantic>>
        +number, kind, status
        +duration_ms, error
        +screenshot, baseline, diff
    }
    class PageError {
        <<Pydantic>>
        +kind, message, url
        +step, count
    }
    class visual {
        <<module>>
        +compare_images() VisualDiff
    }
    class recorder {
        <<module>>
        +record(url) str
        +convert_codegen(source) ConversionResult
    }
    class cli {
        <<module>>
        +main(argv) int
    }
    cli ..> runner
    cli ..> recorder
    runner ..> PageErrorCollector : her koşuda
    runner ..> RunResult : üretir
    PageErrorCollector ..> PageError
    RunResult "1" *-- "0..*" StepResult
    RunResult "1" *-- "0..*" PageError
    RunResult "1" o-- "0..*" RunResult : denemeler / satırlar
    runner ..> visual : expectScreenshot
```
