import unittest
from shortcut_studio.compiler import compile_workflow, WorkflowError

class CompilerTests(unittest.TestCase):
    def test_rejects_unverified_starter_schema(self):
        with self.assertRaisesRegex(WorkflowError, "schema is not verified"):
            compile_workflow("Hello", [{
                "identifier": "is.workflow.actions.gettext",
                "parameters": {"WFTextActionText": "Hello"}
            }])

    def test_rejects_unknown_action(self):
        with self.assertRaises(WorkflowError):
            compile_workflow("Bad", [{"identifier": "made.up.action", "parameters": {}}])

    def test_rejects_unverified_identifier_even_with_empty_parameters(self):
        with self.assertRaisesRegex(WorkflowError, "schema is not verified"):
            compile_workflow("Bad", [{"identifier": "is.workflow.actions.openapp", "parameters": {}}])

    def test_rejects_flat_control_flow(self):
        with self.assertRaisesRegex(WorkflowError, "schema is not verified"):
            compile_workflow("Bad", [{"identifier": "is.workflow.actions.conditional", "parameters": {}}])

if __name__ == "__main__":
    unittest.main()
