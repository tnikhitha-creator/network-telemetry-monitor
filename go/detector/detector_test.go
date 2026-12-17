package detector

import (
	"math/rand"
	"testing"
)

// Mirrors tests/test_detector.py.

func f(x float64) *float64 { return &x }

func normalSeries(n int, seed int64) []float64 {
	r := rand.New(rand.NewSource(seed))
	out := make([]float64, n)
	for i := range out {
		out[i] = 20 + r.NormFloat64()
	}
	return out
}

func TestZScoreQuietOnNormalData(t *testing.T) {
	d := NewRollingZScore()
	flags := 0
	for _, x := range normalSeries(100, 1) {
		if hit, _ := d.Update(f(x)); hit {
			flags++
		}
	}
	// threshold 2.5 on ~80 scored points: an occasional false alarm is
	// expected from Gaussian noise; what we check is that it does not flood
	if flags > 5 {
		t.Fatalf("expected <= 5 false alarms, got %d", flags)
	}
}

func TestZScoreFlagsSpike(t *testing.T) {
	d := NewRollingZScore()
	for _, x := range normalSeries(100, 1) {
		d.Update(f(x))
	}
	if hit, _ := d.Update(f(80)); !hit {
		t.Fatal("spike not flagged")
	}
}

func TestEWMAFlagsSpike(t *testing.T) {
	d := NewEWMA()
	for _, x := range normalSeries(100, 1) {
		d.Update(f(x))
	}
	if hit, _ := d.Update(f(80)); !hit {
		t.Fatal("spike not flagged")
	}
}

func TestEWMAKeepsFlaggingDuringOutage(t *testing.T) {
	// The bug we fixed: a long outage used to be absorbed into the baseline.
	d := NewEWMA()
	d.MaxFrozen = 1000
	for _, x := range normalSeries(100, 1) {
		d.Update(f(x))
	}
	for i := 0; i < 20; i++ {
		if hit, _ := d.Update(f(80)); !hit {
			t.Fatalf("outage point %d not flagged", i)
		}
	}
}

func TestEWMARebaselinesAfterLevelShift(t *testing.T) {
	d := NewEWMA()
	d.MaxFrozen = 10
	for _, x := range normalSeries(100, 1) {
		d.Update(f(x))
	}
	for i := 0; i < 10; i++ {
		d.Update(f(80))
	}
	if hit, _ := d.Update(f(80)); hit {
		t.Fatal("still flagging after re-baseline")
	}
}

func TestFailedProbeIsAnomaly(t *testing.T) {
	if hit, _ := NewRollingZScore().Update(nil); !hit {
		t.Fatal("z-score: nil not flagged")
	}
	if hit, _ := NewEWMA().Update(nil); !hit {
		t.Fatal("ewma: nil not flagged")
	}
}

func TestMinAbsFloorIgnoresTinyChanges(t *testing.T) {
	plain, floored := NewRollingZScore(), NewRollingZScore()
	floored.MinAbs = 20
	for i := 0; i < 100; i++ {
		x := 2.0 + float64(i%3)*0.01
		plain.Update(f(x))
		floored.Update(f(x))
	}
	if hit, _ := plain.Update(f(5)); !hit {
		t.Fatal("plain detector should flag a 3 ms wobble")
	}
	if hit, _ := floored.Update(f(5)); hit {
		t.Fatal("floored detector should ignore a 3 ms wobble")
	}
	if hit, _ := floored.Update(f(200)); !hit {
		t.Fatal("floored detector should flag a big change")
	}
}

// Benchmarks: cost of one Update on a realistic latency series.
// Run with:  cd go && go test -bench . -benchmem ./detector

func benchSeries() []float64 { return normalSeries(10000, 42) }

func BenchmarkZScoreUpdate(b *testing.B) {
	s, d := benchSeries(), NewRollingZScore()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		x := s[i%len(s)]
		d.Update(&x)
	}
}

func BenchmarkEWMAUpdate(b *testing.B) {
	s, d := benchSeries(), NewEWMA()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		x := s[i%len(s)]
		d.Update(&x)
	}
}
