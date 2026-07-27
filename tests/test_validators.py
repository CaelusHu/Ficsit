import inspect

from ficsit.validators.base import Validator
from ficsit.validators.test_validator import TestValidator
from ficsit.models import ValidationResult


def test_validator_is_abstract():
    assert inspect.isabstract(Validator)


def test_test_validator_parse_passed():
    output = "tests/test_example.py::test_foo PASSED  [100%]\n\n1 passed in 0.01s"
    validator = TestValidator()
    result = validator.parse_output(output, 0)
    assert result.passed == True


def test_test_validator_parse_failed():
    output = "FAILED tests/test_example.py::test_foo - AssertionError: assert 1 == 2\n\n1 failed in 0.01s"
    validator = TestValidator()
    result = validator.parse_output(output, 1)
    assert result.passed == False
    assert "AssertionError" in result.message


def test_test_validator_parse_error():
    output = "ERROR collecting test_example.py - ModuleNotFoundError: No module named 'nonexistent'"
    validator = TestValidator()
    result = validator.parse_output(output, 1)
    assert result.passed == False