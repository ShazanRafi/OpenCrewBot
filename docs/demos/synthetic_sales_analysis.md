# Synthetic sales demo analysis

**Data label: entirely fictional demonstration data. These figures describe only `samples/meetuniversity_synthetic_sales.csv` and are not MeetUniversity results.**

## Dataset and method

The fixture contains 12 sample leads and these binary funnel milestones: contacted, counseling booked, application started, and enrolled. Revenue is summed from `revenue_inr`. Calculations are reproducible with the dashboard CSV upload, which analyzes the uploaded file with pandas.

## Funnel

| Stage | Leads | Conversion from previous stage |
| --- | ---: | ---: |
| Sample leads | 12 | — |
| Contacted | 11 | 91.7% of leads |
| Counseling booked | 8 | 72.7% of contacted |
| Application started | 5 | 62.5% of bookings |
| Enrolled | 3 | 60.0% of starts |

Largest observed drop: 3 of 8 booked leads did not start an application. The fixture does not include contact timestamps, counselor availability, or reasons for drop-off, so it cannot explain why.

## Segment summary

| Product line | Leads | Contacted | Booked | Started | Enrolled | Revenue (INR) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Aspirations | 5 | 5 | 4 | 3 | 2 | 27,000 |
| Study Abroad | 5 | 4 | 4 | 2 | 1 | 85,000 |
| School Partnerships | 2 | 2 | 0 | 0 | 0 | 0 |
| **Total** | **12** | **11** | **8** | **5** | **3** | **112,000** |

## Revenue and source observations

- Total sample revenue is INR 112,000 across three enrollments; mean revenue per enrollment is INR 37,333.33.
- Study Abroad accounts for INR 85,000 (75.9% of fixture revenue) from one enrollment.
- Referral contributes INR 100,000 from three leads and two enrollments; website contributes INR 12,000 from five leads and one enrollment; school contributes no revenue from four leads.

## Suggested follow-up for a real dataset

1. Validate event definitions and reconcile whether a lead can have multiple or repeated bookings.
2. Add lead dates, campaign/source detail, contact attempts, response time, counselor capacity, and loss reasons.
3. Investigate the contact-to-booking drop by source and product with a larger sample before changing spend.
4. Verify the high Study Abroad revenue concentration and referral outcomes against the actual finance system.

This fixture is too small and synthetic for statistical conclusions, forecasting, or budget decisions.
