import pytest

from app.core.config import Settings

URL = "postgresql://user:pw@ep-x.eu-central-1.aws.neon.tech/kobigpt?sslmode=require"


@pytest.mark.parametrize("pasted", [
    URL,
    f"  {URL}\n",
    f'"{URL}"',
    f"DATABASE_URL={URL}",
    f"psql '{URL}'",
])
def test_database_url_paste_mistakes_are_cleaned(pasted):
    assert Settings(database_url=pasted, _env_file=None).database_url == URL


def test_mongomock_url_untouched():
    assert Settings(database_url="mongomock://", _env_file=None).database_url == "mongomock://"


def test_llm_key_ignores_paste_whitespace():
    s = Settings(llm_provider="openai", openai_api_key=" tl-abc\n", _env_file=None)
    assert s.llm_key == "tl-abc"
    assert Settings(llm_provider="openai", openai_api_key="  \n", _env_file=None).llm_key is None
