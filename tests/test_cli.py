def test_cli_imports():
    """Just test that cli module can be imported without error."""
    from ficsit import cli
    assert hasattr(cli, "main")