import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import * as api from "../lib/api";
import { AuthProvider } from "../lib/auth";
import { Login, Register, ForgotPassword } from "./Auth";
import PaymentConfirm from "./PaymentConfirm";
import Calculators from "./Calculators";

const wrap = (ui: React.ReactNode, path = "/") => render(<MemoryRouter initialEntries={[path]}><AuthProvider>{ui}</AuthProvider></MemoryRouter>);
beforeEach(() => { vi.restoreAllMocks(); vi.spyOn(api, "refreshSession").mockResolvedValue(false); });

describe("Login", () => {
  it("disables submit until both fields are filled and shows the server error", async () => {
    vi.spyOn(api, "post").mockRejectedValue(new api.ApiError(401, "Incorrect e-mail or password"));
    wrap(<Routes><Route path="/" element={<Login />} /></Routes>);
    const btn = await screen.findByRole("button", { name: "Sign in" }); expect(btn).toBeDisabled();
    await userEvent.type(screen.getByLabelText("E-mail"), "a@b.com"); await userEvent.type(screen.getByLabelText("Password"), "x"); expect(btn).toBeEnabled();
    await userEvent.click(btn); expect(await screen.findByRole("alert")).toHaveTextContent(/Incorrect e-mail or password/);
  });
});
describe("Register", () => {
  it("shows field-level errors returned by the server", async () => {
    vi.spyOn(api, "post").mockRejectedValue(new api.ApiError(422, "Validation failed", { fields: [{ field: "password", message: "too weak" }] }));
    wrap(<Routes><Route path="/" element={<Register />} /></Routes>);
    await userEvent.type(await screen.findByLabelText("Full name"), "Jane Doe"); await userEvent.type(screen.getByLabelText("E-mail"), "j@example.com"); await userEvent.type(screen.getByLabelText(/^Password/), "weakpw1234");
    await userEvent.click(screen.getByRole("button", { name: "Create account" })); expect(await screen.findByText("too weak")).toBeInTheDocument();
  });
});
describe("ForgotPassword", () => {
  it("gives the same neutral confirmation regardless of whether the account exists", async () => {
    vi.spyOn(api, "post").mockResolvedValue({ ok: true });
    wrap(<Routes><Route path="/" element={<ForgotPassword />} /></Routes>);
    await userEvent.type(await screen.findByLabelText("E-mail"), "nobody@example.com"); await userEvent.click(screen.getByRole("button", { name: /send reset link/i }));
    expect(await screen.findByText(/if an account exists/i)).toBeInTheDocument();
  });
});
describe("PaymentConfirm: success only from the server", () => {
  const route = (q: string) => wrap(<Routes><Route path="/payment/confirm" element={<PaymentConfirm />} /></Routes>, "/payment/confirm" + q);
  it("shows success only when the API says status=success", async () => {
    vi.spyOn(api, "get").mockImplementation(async (p: string) => (p.startsWith("/api/payments/") ? { reference: "R1", status: "success", amount: 7990, paid_at: new Date().toISOString(), receipt_number: "RC1", subscription: { subscription_expires_at: new Date().toISOString() } } : { }) as any);
    route("?reference=R1"); expect(await screen.findByText("Payment confirmed")).toBeInTheDocument(); expect(screen.getByText("GH₵79.90")).toBeInTheDocument();
  });
  it("does NOT show success for a pending payment even if the URL claims success", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ reference: "R2", status: "pending", amount: 7990 } as any);
    route("?reference=R2&status=success"); expect(await screen.findByText("Confirming payment")).toBeInTheDocument(); expect(screen.queryByText("Payment confirmed")).toBeNull();
  });
  it("shows failure and a retry link", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ reference: "R3", status: "failed", amount: 7990, gateway_response: "Declined" } as any);
    route("?reference=R3"); expect(await screen.findByText("Payment failed")).toBeInTheDocument(); expect(screen.getByRole("link", { name: "Try again" })).toBeInTheDocument();
  });
  it("handles a missing reference", async () => { route(""); expect(await screen.findByText(/reference missing/i)).toBeInTheDocument(); });
});
describe("Calculators page", () => {
  it("computes CrCl in the browser with formula and warnings, and reports invalid input", async () => {
    vi.spyOn(api, "get").mockResolvedValue([] as any);
    wrap(<Routes><Route path="/" element={<Calculators />} /></Routes>);
    await userEvent.type(await screen.findByLabelText("Age (years)"), "65"); await userEvent.type(screen.getByLabelText("Weight (kg)"), "70"); await userEvent.type(screen.getByLabelText("Serum creatinine"), "120");
    await userEvent.click(screen.getByRole("button", { name: "Calculate" })); const out = await screen.findByTestId("calc-result"); expect(out).toHaveTextContent("53.7"); expect(out).toHaveTextContent(/Formula/); expect(out).toHaveTextContent(/not validated/i);
    await userEvent.clear(screen.getByLabelText("Age (years)")); await userEvent.type(screen.getByLabelText("Age (years)"), "3"); await userEvent.click(screen.getByRole("button", { name: "Calculate" })); expect(await screen.findByRole("alert")).toHaveTextContent(/plausible range/);
  });
});
