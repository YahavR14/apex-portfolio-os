from dataclasses import dataclass


@dataclass
class FeeResult:
    fee_amount: float
    fee_converted_usd: float
    total_cost_basis: float


class FeeService:

    @staticmethod
    def calculate_transaction_fee(
        transaction_value: float,
        fee_percent: float,
        fx_rate: float,
        currency: str,
    ) -> FeeResult:

        fee_amount = transaction_value * (fee_percent / 100)

        if currency == "ILS":
            fee_usd = fee_amount / fx_rate
        else:
            fee_usd = fee_amount

        total_cost = transaction_value + fee_usd

        return FeeResult(
            fee_amount=fee_amount,
            fee_converted_usd=fee_usd,
            total_cost_basis=total_cost,
        )