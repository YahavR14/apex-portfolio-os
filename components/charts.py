import plotly.express as px


class ChartFactory:

    @staticmethod
    def performance_chart(df):
        fig = px.line(
            df,
            x="date",
            y="portfolio_value",
            template="plotly_dark",
        )

        fig.update_layout(
            height=400,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )

        return fig