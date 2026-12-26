const SAMPLE_LOGS = [
  {
    label: "Missing module · pytest",
    log: `==================================== ERRORS ====================================
_____________ ERROR collecting tests/components/dali/test_config_flow.py _____________
ImportError while importing test module '/home/runner/work/core/core/tests/components/dali/test_config_flow.py'.
Traceback:
tests/components/dali/test_config_flow.py:5: in <module>
    from tests.common import MockConfigEntry
E   ModuleNotFoundError: No module named 'tests.common'
=========================== short test summary info ============================
ERROR tests/components/dali/test_config_flow.py`,
  },
  {
    label: "Regex mismatch · pytest",
    log: `=================================== FAILURES ===================================
____________ test_callback_registered_once ____________

    def test_callback_registered_once():
>       with pytest.raises(ValueError, match="Only one OnePerEstimatorCallback"):
            est.fit(X, y)
E       AssertionError: Regex pattern did not match.
E        Regex: 'Only one OnePerEstimatorCallback can be registered to an estimator.'
E        Input: 'Only a single OnePerEstimatorCallback instance can be registered to a given estimator. Got 2.'

sklearn/callback/tests/test_base.py:88: AssertionError`,
  },
  {
    label: "Array device · pytest",
    log: `=================================== FAILURES ===================================
_______________________ test_take_along_axis_device _______________________

    def test_take_along_axis_device(xp):
>       result = take_along_axis(x, idx, axis=0)
E               ValueError: Array indexing is only allowed when array to be indexed and all indexing arrays are on the same device.

sklearn/utils/tests/test_array_api.py:210: ValueError
=========================== short test summary info ============================
FAILED sklearn/utils/tests/test_array_api.py::test_take_along_axis_device - ValueError: Array indexing is only allowed when array to be indexed and all indexing arrays are on the same device.`,
  },
  {
    label: "Compile error · Gradle",
    log: `> Task :documentation:compileToolsJava FAILED
/home/runner/work/junit/junit/documentation/src/tools/java/ApiReportGenerator.java:160: error: cannot find symbol
                        .filter(it -> !it.getAnnotationInfo(API.class).isInherited())
                                          ^
  symbol:   method getAnnotationInfo(Class<API>)`,
  },
  {
    label: "Runner closed · Vitest",
    log: ` FAIL  playground/hmr/__tests__/hmr.spec.ts > delete file should not break hmr
Error: Vite module runner has been closed.
 ❯ playground/hmr/__tests__/hmr.spec.ts:12:5`,
  },
];

export default SAMPLE_LOGS;