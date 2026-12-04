import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DashboardOverview } from "../DashboardOverview";

const mocks = vi.hoisted(() => ({
	useApiHealth: vi.fn(),
	refetch: vi.fn(),
}));

vi.mock("@/queries", () => ({
	useApiHealth: mocks.useApiHealth,
}));

const mockQuery = (state: Record<string, unknown>) =>
	mocks.useApiHealth.mockReturnValue({
		data: undefined,
		isPending: false,
		isError: false,
		error: null,
		isFetching: false,
		refetch: mocks.refetch,
		...state,
	});

describe("DashboardOverview", () => {
	beforeEach(() => {
		vi.resetAllMocks();
	});

	it("shows skeletons while the health check loads", () => {
		mockQuery({ isPending: true });

		render(<DashboardOverview />);

		expect(screen.getAllByTestId("stat-skeleton")).toHaveLength(3);
	});

	it("shows database and pgvector status from the API", () => {
		mockQuery({
			data: {
				status: "ok",
				database: { connected: true, pgvector_version: "0.8.0" },
			},
		});

		render(<DashboardOverview />);

		expect(screen.getByText("Connected")).toBeTruthy();
		expect(screen.getByText("0.8.0")).toBeTruthy();
	});

	it("flags an unreachable database", () => {
		mockQuery({
			data: {
				status: "ok",
				database: { connected: false, pgvector_version: null },
			},
		});

		render(<DashboardOverview />);

		expect(screen.getByText("Unreachable")).toBeTruthy();
		expect(screen.getByText("Not installed")).toBeTruthy();
	});

	it("shows the error and retries when the API is down", async () => {
		mockQuery({ isError: true, error: new Error("Network Error") });

		render(<DashboardOverview />);
		await userEvent.click(screen.getByRole("button", { name: "Retry" }));

		expect(screen.getByText("Network Error")).toBeTruthy();
		expect(mocks.refetch).toHaveBeenCalledOnce();
	});
});
