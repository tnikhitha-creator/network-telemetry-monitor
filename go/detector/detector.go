// Package detector is a Go port of detector.py: streaming rolling z-score and
// EWMA anomaly detectors with the "freeze the baseline during anomalies" fix
// and the minimum-size rule. Defaults match the tuned Python values.
//
// Update takes one value at a time. A nil value (failed probe) is always an
// anomaly with score +Inf.
package detector

import "math"

// RollingZScore flags x when it is more than Threshold standard deviations
// from the mean of the last Window normal points.
type RollingZScore struct {
	Window, MinPoints, MaxFrozen int
	Threshold, MinAbs, MinRel    float64
	FreezeOnAnomaly              bool

	values          []float64 // ring buffer of the window
	head, n         int
	total, totalSq  float64
	frozen          int
	recentAnomalies []float64
}

// NewRollingZScore returns a detector with the tuned defaults
// (window 120, threshold 2.5, max_frozen 240).
func NewRollingZScore() *RollingZScore {
	return &RollingZScore{Window: 120, Threshold: 2.5, MinPoints: 20,
		FreezeOnAnomaly: true, MaxFrozen: 240}
}

func (d *RollingZScore) add(x float64) {
	if d.values == nil {
		d.values = make([]float64, d.Window)
	}
	if d.n == d.Window {
		old := d.values[d.head]
		d.total -= old
		d.totalSq -= old * old
	} else {
		d.n++
	}
	d.values[d.head] = x
	d.head = (d.head + 1) % d.Window
	d.total += x
	d.totalSq += x * x
}

func (d *RollingZScore) reset(points []float64) {
	d.values, d.head, d.n, d.total, d.totalSq = nil, 0, 0, 0, 0
	if len(points) > d.Window {
		points = points[len(points)-d.Window:]
	}
	for _, p := range points {
		d.add(p)
	}
}

// Update feeds one value and returns (isAnomaly, zScore).
func (d *RollingZScore) Update(v *float64) (bool, float64) {
	if v == nil {
		return true, math.Inf(1)
	}
	x := *v
	if d.n < d.MinPoints {
		d.add(x)
		return false, 0
	}
	n := float64(d.n)
	mean := d.total / n
	variance := math.Max(d.totalSq/n-mean*mean, 0)
	std := math.Max(math.Sqrt(variance), 1e-9)
	z := (x - mean) / std
	floor := math.Max(d.MinAbs, d.MinRel*math.Abs(mean))
	anomaly := math.Abs(z) > d.Threshold && math.Abs(x-mean) >= floor
	if !d.FreezeOnAnomaly || !anomaly {
		d.frozen = 0
		d.recentAnomalies = d.recentAnomalies[:0]
		d.add(x)
	} else {
		d.frozen++
		d.recentAnomalies = append(d.recentAnomalies, x)
		if d.frozen >= d.MaxFrozen {
			d.reset(append([]float64(nil), d.recentAnomalies...))
			d.frozen = 0
			d.recentAnomalies = d.recentAnomalies[:0]
		}
	}
	return anomaly, z
}

// EWMA keeps an exponentially weighted mean and variance. Anomalous points do
// not update the baseline; after MaxFrozen anomalies in a row it re-baselines
// on the new level (a real level shift).
type EWMA struct {
	Alpha, Threshold, MinAbs, MinRel float64
	Warmup, MaxFrozen                int
	FreezeOnAnomaly                  bool

	warm        []float64
	mean, vari  float64
	initialised bool
	n, frozen   int
}

// NewEWMA returns a detector with the tuned defaults
// (alpha 0.02, threshold 2.5, max_frozen 240). Warm-up is max(20, 2/alpha).
func NewEWMA() *EWMA {
	return &EWMA{Alpha: 0.02, Threshold: 2.5, Warmup: 20, MaxFrozen: 240, FreezeOnAnomaly: true}
}

func (d *EWMA) warmup() int {
	w := int(math.Round(2 / d.Alpha))
	if d.Warmup > w {
		return d.Warmup
	}
	return w
}

func (d *EWMA) learn(x float64) {
	if !d.initialised {
		d.mean, d.initialised = x, true
		return
	}
	diff := x - d.mean
	d.mean += d.Alpha * diff
	d.vari = (1 - d.Alpha) * (d.vari + d.Alpha*diff*diff)
}

// Update feeds one value and returns (isAnomaly, zScore).
func (d *EWMA) Update(v *float64) (bool, float64) {
	if v == nil {
		return true, math.Inf(1)
	}
	x := *v
	d.n++
	if w := d.warmup(); d.n <= w {
		d.warm = append(d.warm, x)
		if d.n == w {
			k := float64(len(d.warm))
			sum := 0.0
			for _, p := range d.warm {
				sum += p
			}
			d.mean = sum / k
			ss := 0.0
			for _, p := range d.warm {
				ss += (p - d.mean) * (p - d.mean)
			}
			d.vari = ss / k
			d.initialised = true
			d.warm = nil
		}
		return false, 0
	}
	std := math.Max(math.Sqrt(d.vari), 1e-9)
	z := (x - d.mean) / std
	floor := math.Max(d.MinAbs, d.MinRel*math.Abs(d.mean))
	anomaly := math.Abs(z) > d.Threshold && math.Abs(x-d.mean) >= floor
	switch {
	case !d.FreezeOnAnomaly:
		d.learn(x) // original (buggy) behaviour: always learn
	case anomaly:
		d.frozen++
		if d.frozen >= d.MaxFrozen {
			d.mean, d.frozen = x, 0
		}
	default:
		d.frozen = 0
		d.learn(x)
	}
	return anomaly, z
}
