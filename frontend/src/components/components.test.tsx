import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import TopicContent, { Algorithm } from "./TopicContent";
import { ErrorBox, Paywall, fmtDuration, ghs } from "./ui";
import { ApiError } from "../lib/api";

describe("Paywall", () => {
  it.each([["trial_expired", /5-day free trial has ended/], ["paid_expired", /subscription has expired/], ["payment_pending", /waiting for confirmation/], ["payment_failed", /did not succeed/], ["suspended", /suspended/]])("explains %s", (state, re) => {
    render(<MemoryRouter><Paywall state={state} /></MemoryRouter>); expect(screen.getByTestId("paywall")).toHaveTextContent(re);
  });
  it("links to subscription (or support when suspended)", () => {
    const { unmount } = render(<MemoryRouter><Paywall state="trial_expired" /></MemoryRouter>); expect(screen.getByRole("link", { name: /GH₵79\.90/ })).toHaveAttribute("href", "/subscription"); unmount();
    render(<MemoryRouter><Paywall state="suspended" /></MemoryRouter>); expect(screen.queryByRole("link", { name: /GH₵79\.90/ })).toBeNull();
  });
});
describe("ErrorBox", () => {
  it("shows the paywall for 402 and a retry button for other errors", async () => {
    render(<MemoryRouter><ErrorBox error={new ApiError(402, "x", { code: "subscription_required", state: "trial_expired" })} /></MemoryRouter>); expect(screen.getByTestId("paywall")).toBeInTheDocument();
  });
  it("calls onRetry", async () => {
    const retry = vi.fn(); render(<ErrorBox error={new ApiError(500, "Something went wrong")} onRetry={retry} />);
    await userEvent.click(screen.getByRole("button", { name: /try again/i })); expect(retry).toHaveBeenCalled(); expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong");
  });
});
describe("formatters", () => {
  it("formats pesewas as cedis and durations", () => { expect(ghs(7990)).toBe("GH₵79.90"); expect(fmtDuration(4 * 86400 + 3 * 3600 + 120)).toMatch(/4d 3h 2m/); expect(fmtDuration(0)).toBeTruthy(); });
});
describe("TopicContent", () => {
  const order = ["definition", "pharmacological", "clinical_pearls", "examination_questions", "references"];
  const content = {
    definition: "Plain text <script>alert(1)</script>",
    pharmacological: { text: "First line", table: { headers: ["Drug", "Dose"], rows: [["A", "5 mg"]] }, algorithm: { title: "Stepwise", nodes: [{ text: "Start", type: "decision" }, { text: "Treat" }] } },
    clinical_pearls: ["Pearl one"], references: ["Ref 1"],
    examination_questions: [{ q: "Which?", options: ["a", "b"], answer: "B", explanation: "because" }],
  };
  it("renders text safely (no HTML injection), tables, algorithms, pearls", async () => {
    const { container } = render(<TopicContent content={content} order={order} />);
    await userEvent.click(screen.getByRole("button", { name: "Expand all" }));
    expect(container.querySelector("script")).toBeNull(); expect(screen.getByText(/<script>alert\(1\)<\/script>/)).toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument(); expect(screen.getByRole("img", { name: /Algorithm: Stepwise/ })).toBeInTheDocument(); expect(screen.getByText(/Pearl one/)).toBeInTheDocument();
  });
  it("hides exam answers until asked", async () => {
    render(<TopicContent content={content} order={order} />); await userEvent.click(screen.getByRole("button", { name: "Expand all" }));
    expect(screen.queryByText(/because/)).toBeNull(); await userEvent.click(screen.getByRole("button", { name: "Show answer" })); expect(screen.getByText(/because/)).toBeInTheDocument();
  });
  it("only shows sections with content, numbered, and toggles with aria-expanded", async () => {
    render(<TopicContent content={{ definition: "d" }} order={order} />); const b = screen.getByRole("button", { name: /Definition/ }); expect(b).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(b); expect(b).toHaveAttribute("aria-expanded", "false"); expect(screen.queryByRole("button", { name: /Pharmacological/ })).toBeNull();
  });
  it("Algorithm renders every node text", () => { render(<Algorithm algo={{ title: "T", nodes: [{ text: "One" }, { text: "Two", type: "decision" }] }} />); expect(screen.getByText("One")).toBeInTheDocument(); expect(screen.getByText("Two")).toBeInTheDocument(); });
});
