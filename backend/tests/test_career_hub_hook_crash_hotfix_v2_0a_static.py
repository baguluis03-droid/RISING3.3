from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAREER = ROOT / "frontend" / "app" / "(tabs)" / "career.tsx"


def test_career_hooks_are_declared_before_loading_return():
    source = CAREER.read_text(encoding="utf-8")
    loading_return = 'if (!data) return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;'
    assert loading_return in source
    before_loading = source.split(loading_return)[0]
    assert 'const skillSummary = useMemo(() => summarizeSkills(skills), [skills]);' in before_loading
    assert 'const marketSummary = useMemo(() => summarizeMarkets(regional, artist.home_market), [regional, artist.home_market]);' in before_loading


def test_career_no_destructuring_after_loading_return():
    source = CAREER.read_text(encoding="utf-8")
    loading_return = 'if (!data) return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;'
    after_loading = source.split(loading_return, 1)[1]
    assert 'const { artist, state } = data;' not in after_loading
