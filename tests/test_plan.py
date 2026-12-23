from pathlib import Path

from dahan_os.cli import load_post
from dahan_os.social.plan import write

EX = Path(__file__).parents[1] / "examples/brief.example.toml"


def test_plan_writes_valid_spaced_posts(tmp_path):
    files = write(str(EX), str(tmp_path))
    assert len(files) == 3
    posts = [load_post(str(f)) for f in sorted(files)]
    # Mon 09:30, Mon 18:00, Wed 09:30 Pacific
    assert [p.publish_at.isoformat() for p in posts] == [
        "2027-01-04T09:30:00-08:00", "2027-01-04T18:00:00-08:00", "2027-01-06T09:30:00-08:00"]
    assert posts[0].overrides["primefive_ig"].endswith("#midcitylosangeles")
    assert "#" not in posts[0].text  # hashtags only on IG
    assert len(posts[1].media) == 2 and posts[0].campaign == "849curson"
    assert "primefive_ig" not in posts[2].targets  # no media -> no IG
    assert posts[2].link.endswith("/contactus")
    assert write(str(EX), str(tmp_path)) == []  # existing files kept
