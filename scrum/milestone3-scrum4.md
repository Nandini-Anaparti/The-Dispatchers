# Sprint Planning – Milestone 3 (Scrum 4)

## Sprint Information

- **Sprint / Milestone:** Milestone 3 – System Completion, Reliability, and Release
- **Sprint dates:** [2026-11-23 to 2026-12-04]
- **Planning meeting date:** [2026-11-23, 12:30 pm]
- **Facilitator:** [Nandini Anaparti]
- **Internal deadline:** Wednesday, December 2, 2026

### Team Members

- [ ] Nandini Anaparti
- [ ] Doménica Vizcaino Andrade
- [ ] Ayah Hamdona
- [ ] Anjana Ratnala

---

## 1. Sprint Goal

> What should the team have working by the end of this sprint?

**Sprint Goal:**

By the end of Milestone 3, the team will finish the checkout reliability, delivery management, order lifecycle, and reporting features. The full workflow should work from placing an order through delivery completion and reporting, with the correct permissions and saved order information.

The final milestone should also improve the existing system, not just add more features. For every implementation, the team will use integration and test results to identify weaknesses, fix them, and refactor existing code where needed. The internal deadline is Wednesday, December 2, leaving the remaining time for integration, testing, documentation, and submission.

---

## 2. User Stories / Sprint Scope

The following work was divided among team members during the meeting. User stories and the summarized acceptance criteria are based on the corresponding GitHub issues and epics.

### Checkout Hardening and Historical Integrity (Nandini) – Epic #147

Three user stories:

- [ ] **#148 – Preserve Delivery Addresses in Existing Orders.** As a customer, I want my previous orders to keep the delivery address used when I placed them. Checkout saves an address snapshot, later profile changes affect only new orders, and older orders remain readable.
- [ ] **#149 – Handle Checkout Failures and Prevent Duplicate Orders.** As a customer, I want to retry checkout without losing my cart or placing the same order twice. Failed order saves must leave the cart active, and a retry after a cart-update failure must recover the saved order.
- [ ] **#150 – Add Regression Tests for Checkout and Historical Order Integrity.** As a developer, I want tests for address snapshots, historical prices, persistence failures, repeated checkout, and simultaneous checkout requests. Tests must use separate JSON files and preserve existing functionality.

### Order Lifecycle Integration and Authorization (Doménica)

Three user stories:

- [ ] **#161 – Integrate Order-State Transitions with Delivery.** Only eligible ready orders can enter delivery. Dispatch requires an assigned driver, delivery completion updates the order, and invalid transitions must not change saved data.
- [ ] **#162 – Enforce Authorization and Order-State Consistency.** Customers can access only their own orders, restaurant managers can manage only their restaurants' orders, and only authorized users can manage deliveries. Cancelled and completed orders must not return to active states.
- [ ] **#163 – Implement Lifecycle and Authorization Regression Tests.** Test valid and invalid transitions, cancellation, permissions, failed writes, and consistency between order and delivery information after restarts.

### Delivery Management (Doménica and Ayah) – Epic #57

Five user stories in total:

- [ ] **#58 – Create a Delivery for an Eligible Order (Doménica).** Create and save a pending delivery only for an eligible order. Reject missing, ineligible, and duplicate active deliveries.
- [ ] **#59 – Assign a Driver (Ayah).** Allow valid driver assignments before dispatch and preserve assignments after restarting the application.
- [ ] **#60 – Retrieve Delivery Information (Ayah).** Allow authorized users to retrieve saved delivery information. Customers must not be able to view another customer's delivery.
- [ ] **#61 – Update Delivery Progress (Ayah).** Accept valid delivery transitions, reject invalid or backward transitions, and keep order and delivery statuses consistent.
- [ ] **#62 – Complete a Delivery (Ayah).** Complete an eligible delivery and mark its order delivered without changing the original order details.

### Reporting and Release (Nandini and Anjana) – Epic #151

Five user stories in total:

- [ ] **#152 – Generate Revenue by Restaurant (Nandini).** As an admin, I want restaurant revenue calculated from saved delivered/completed orders. Exclude cancelled and incomplete orders, keep reports read-only, and use the original order totals rather than current menu prices. **Dependency: none.**
- [ ] **#153 – Most-Ordered Items (Anjana).** Report the most frequently ordered items using saved order-item snapshots, without changing existing data. Keep items from different restaurants separate.
- [ ] **#154 – Order Counts by Status (Anjana).** Report the number of saved orders grouped by their current statuses, including cancelled and completed orders, without modifying the saved orders.
- [ ] **#155 – Complete End-to-End Testing (Anjana).** Verify that the complete application works across checkout, orders, delivery, and reporting after integration.
- [ ] **#156 – Final Documentation and Release (Anjana).** Complete the final documentation, testing evidence, and release preparation.

---

## 3. Task Breakdown and Responsibilities

### Nandini – Checkout, Revenue Reporting, and Scrum

- [ ] Complete user stories #148, #149, and #150 for checkout reliability and historical order data.
- [ ] Complete revenue by restaurant (#152).
- [ ] Prepare the Milestone 3 scrum notes.
- [ ] Add or verify regression and integration tests for her changes.
- [ ] Review relevant Pull Requests and update documentation/provenance for her work.
- Prepare the Docker demo and release packaging with Doménica.

### Doménica – Order Lifecycle, Delivery Creation, and Submission

- [ ] Complete order lifecycle and authorization stories #161, #162, and #163.
- [ ] Complete delivery creation (#58).
- [ ] Coordinate order/delivery integration with Ayah.
- [ ] Coordinate the final submission.
- Prepare the Docker demo and release packaging with Nandini.
- [ ] Add or verify tests and make improvements identified through testing.

### Ayah – Delivery Management

- [ ] Complete driver assignment (#59).
- [ ] Complete delivery retrieval (#60).
- [ ] Complete delivery progress updates (#61).
- [ ] Complete delivery completion and order synchronization (#62).
- [ ] Integrate with the delivery creation and order lifecycle work.
- [ ] Add or verify tests and address issues found during integration.

### Anjana – Reporting, Testing, and Release

- [ ] Complete the most-ordered items report (#153).
- [ ] Complete the order counts by status report (#154).
- [ ] Complete end-to-end testing (#155).
- [ ] Complete final documentation and release (#156).
- [ ] Coordinate with all team members for the final integrated tests and documentation.

### Whole Team

- [ ] Finish assigned implementation work by the internal deadline: Wednesday, December 2.
- [ ] For every implementation, use test and integration evidence to identify weaknesses and improve or refactor the system where appropriate.
- [ ] Complete PR reviews, merge the work in dependency order, and confirm the full pytest suite passes.
- [ ] Update the GitHub board and required documentation before submission.

---

## 4. Dependencies and Integration

| Dependency | Related User Stories | Who Is Responsible? | Planned Resolution |
|---|---|---|---|
| Checkout hardening builds on the M2 cart, checkout, and order implementation | #148, #149 | Nandini | Keep existing checkout validation and pricing working while adding address snapshots and recovery. |
| Historical checkout regression tests depend on the two checkout changes | #150 after #148 and #149 | Nandini | Test the combined behavior after the implementation changes are available. |
| Delivery management depends on delivery creation | #59–#62 after #58 | Doménica + Ayah | Integrate creation first, then assignment, retrieval, progress, and completion. |
| Order lifecycle synchronization depends on delivery state and driver assignment | #161–#163 and #58–#62 | Doménica + Ayah | Agree on the order/delivery transitions and test them together. |
| Revenue reporting can start independently, but final reporting must use saved order states | #152; reporting epic #151 | Nandini | Implement the report without waiting for other new features, then verify it after integration. |
| End-to-end testing depends on the remaining implementations | #155 | Anjana + Entire team | Run the full customer-to-delivery-to-reporting workflow after the features are integrated. |
| Final documentation and release depend on integration and test results | #156 | Anjana + Entire team; Doménica coordinating submission | Finish reviews, confirm tests, update documentation, and prepare the release. |

### Integration Plan

Each team member will work through the assigned GitHub issues and acceptance criteria. Changes will be developed on feature branches and reviewed through Pull Requests before merging.

The team will first integrate the dependent delivery and order lifecycle work, then verify the reports against saved order data. End-to-end testing will cover the full process: **Customer → Restaurant → Menu → Cart → Checkout → Order → Delivery → Reporting**.

All implementations must include test evidence. Where the tests or integration work show problems with the existing design, the team will make the necessary improvements rather than only adding the new feature.

---

## 5. Risks and Potential Blockers

| Risk / Blocker | Impact | Planned Action | Owner |
|---|---|---|---|
| The internal deadline is Wednesday, December 2 | Limited time for integration and fixes | Finish assigned work by Wednesday and use the remaining time for testing, reviews, and submission | Entire team |
| Delivery and order lifecycle changes depend on each other | Features may conflict or not work together | Doménica and Ayah coordinate status rules and merge dependent work in order | Doménica + Ayah |
| Checkout or delivery persistence failures | Duplicate orders or inconsistent saved states | Add failure and retry tests and correct issues found | Nandini + Doménica + Ayah |
| Reporting depends on correct saved order information | Incorrect reports after integration | Test reports against historical orders and completed deliveries | Nandini + Anjana |
| Merge conflicts or insufficient regression coverage | Existing functionality may break | Review conflicts carefully, preserve both implementations, and run the full pytest suite | Entire team |
| Final testing and documentation depend on everyone's work | Release preparation may be delayed | Share completed work and test evidence with Anjana and Doménica before the final release | Entire team |

---

## 6. Definition of Done

- [ ] User story acceptance criteria are satisfied.
- [ ] Business logic remains in the appropriate service layer, with persistence in the repository layer.
- [ ] Relevant unit tests and API/integration tests are included.
- [ ] Tests include failure cases and regression coverage where applicable.
- [ ] Integration and test evidence has been used to identify weaknesses, and the necessary improvements or refactoring have been completed.
- [ ] The changed functionality works with the other parts of the application.
- [ ] The full pytest suite and CI checks pass.
- [ ] The Pull Request describes the changes and the tests performed.
- [ ] At least one teammate has reviewed the PR and any required feedback has been addressed.
- [ ] README, provenance, and other relevant documentation are updated.
- [ ] The GitHub issue/board is updated and the changes are merged.
- [ ] No known critical defects remain before release.

---

## 7. Sprint Commitment

| Team Member | Initial Responsibilities | Confirmed |
|---|---|---|
| Nandini Anaparti | Checkout hardening #148–#150, revenue report #152, scrum notes, Docker release with Doménica | [ ] |
| Doménica Vizcaino Andrade | Order lifecycle #161–#163, delivery creation #58, Docker release with Nandini, submission coordination | [ ] |
| Ayah Hamdona | Driver assignment #59, delivery retrieval #60, delivery progress #61, delivery completion #62 | [ ] |
| Anjana Ratnala | Most-ordered items #153, order counts #154, end-to-end testing #155, documentation/release #156 | [ ] |

---

## Meeting Notes

- Reviewed the remaining Milestone 3 work and divided it among the four team members.
- **Internal deadline: Wednesday, December 2, 2026.**
- The final milestone must include improvements to the existing system, not only new features. Every implementation should use integration and test evidence to identify problems and refactor where needed.
- Nandini is responsible for checkout reliability, historical order integrity, revenue reporting, and scrum notes.
- Doménica is responsible for order lifecycle integration, authorization, delivery creation, and submission coordination.
- Nandini Anaparti and Doménica Vizcaino Andrade worked together on the Milestone 3 Docker setup and demo packaging. Doménica prepared the two-image demo package, and Nandini integrated the Docker setup into `main` through [PR #170](https://github.com/Nandini-Anaparti/The-Dispatchers/pull/170).
- Ayah is responsible for driver assignment, delivery retrieval, delivery progress, and completing deliveries.
- Anjana is responsible for the remaining reporting stories, end-to-end testing, and final documentation/release.
- Revenue by restaurant can be started independently.
- The remaining delivery-management stories depend on delivery creation. Order lifecycle work must be tested with delivery progress.
- End-to-end testing and release preparation depend on the team's completed and integrated work.
- The team will use the GitHub user stories and acceptance criteria to check that the work is complete.
