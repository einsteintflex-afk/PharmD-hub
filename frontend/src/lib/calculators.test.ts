import vectors from "../../../shared/calculator_vectors.json";
import { calculators, CalcError } from "./calculators";

const dig = (o: any, p: string) => p.split(".").reduce((a, k) => a[k], o);

describe("calculators match independently computed vectors (shared with the backend tests)", () => {
  for (const c of vectors.cases as any[]) {
    it(`${c.calc} ${c.path} = ${c.expected}`, () => {
      const out = calculators[c.calc](c.input);
      const got = dig(out, c.path);
      if (typeof c.expected === "string") expect(got).toBe(c.expected);
      else expect(Math.abs(got - c.expected)).toBeLessThanOrEqual(c.tol);
      expect(out.formula).toBeTruthy();
      expect(out.interpretation).toBeTruthy();
      expect(Array.isArray(out.warnings)).toBe(true);
    });
  }
  for (const c of vectors.invalid as any[]) {
    it(`rejects invalid input for ${c.calc}: ${JSON.stringify(c.input).slice(0, 60)}`, () => {
      expect(() => calculators[c.calc](c.input)).toThrow(CalcError);
    });
  }
});

describe("behaviours", () => {
  it("never returns NaN for empty strings", () => {
    expect(() => calculators.bmi({ weight_kg: "", height_cm: 170 })).toThrow(CalcError);
    expect(() => calculators["iv-rate"]({ volume_ml: null, hours: 2 })).toThrow(CalcError);
  });
  it("sex factor for female CrCl is 0.85", () => {
    const m = calculators["cockcroft-gault"]({ age: 60, sex: "male", weight_kg: 70, scr: 100 }).result.crcl_actual_ml_min;
    const f = calculators["cockcroft-gault"]({ age: 60, sex: "female", weight_kg: 70, scr: 100 }).result.crcl_actual_ml_min;
    expect(f / m).toBeCloseTo(0.85, 2);
  });
  it("paediatric dose cap", () => {
    const o = calculators["paediatric-dose"]({ weight_kg: 20, mg_per_kg: 50, doses_per_day: 3, per: "day", max_daily_mg: 900, conc_mg_per_ml: 50 });
    expect(o.result.daily_mg).toBe(900); expect(o.result.capped_at_maximum).toBe(true); expect(o.result.volume_ml_per_dose).toBe(6);
  });
});
