from flask import Blueprint, jsonify, session, render_template, request
from db import get_db_connection
from datetime import datetime


reports_routes = Blueprint("reports_routes", __name__)


# =========================================================
# BUSINESS TIMEZONE
# =========================================================

BUSINESS_TIMEZONE = "Africa/Nairobi"


# =========================================================
# ADMIN CHECK
# =========================================================

def admin_required():
    return (
        "user_id" in session
        and session.get("role") == "ADMIN"
    )
# =========================================================
# CUSTOM REPORT DATE RANGE VALIDATION
# =========================================================

def get_report_date_range():

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    # Both dates must be supplied together
    if bool(start_date) != bool(end_date):
        return None, None, "Both start_date and end_date are required."

    # No custom range selected
    if not start_date and not end_date:
        return None, None, None

    try:
        start_date = datetime.strptime(
            start_date,
            "%Y-%m-%d"
        ).date()

        end_date = datetime.strptime(
            end_date,
            "%Y-%m-%d"
        ).date()

    except ValueError:
        return None, None, "Invalid date. Use YYYY-MM-DD."

    if start_date.isoformat() != request.args.get("start_date"):
        return None, None, "Invalid start date format."

    if end_date.isoformat() != request.args.get("end_date"):
        return None, None, "Invalid end date format."

    if start_date > end_date:
        return None, None, "Start date cannot be after end date."

    return start_date, end_date, None


# =========================================================
# REPORT SUMMARY
# =========================================================

@reports_routes.route("/api/reports/summary", methods=["GET"])
def report_summary():

    if not admin_required():
        return jsonify({
            "error": "Admin access required."
        }), 403

    # -----------------------------------------------------
    # Get requested report period
    # -----------------------------------------------------

    period = request.args.get(
        "period",
        "daily"
    ).lower()

    allowed_periods = [
        "daily",
        "weekly",
        "monthly",
        "annually",
        "all"
    ]

    if period not in allowed_periods:
        return jsonify({
            "error": "Invalid report period."
        }), 400

    # -----------------------------------------------------
    # Optional custom calendar date range
    # -----------------------------------------------------

    start_date, end_date, date_range_error = get_report_date_range()

    if date_range_error:
        return jsonify({
            "error": date_range_error
        }), 400

    # -----------------------------------------------------
    # Optional single calendar date
    # -----------------------------------------------------

    selected_date = request.args.get("date")

    if start_date and selected_date:
        return jsonify({
            "error": "Use either a single date or a custom date range, not both."
        }), 400

    if selected_date:
        try:
            selected_date = datetime.strptime(
                selected_date,
                "%Y-%m-%d"
            ).date()

            if selected_date.isoformat() != request.args.get("date"):
                return jsonify({
                    "error": "Invalid date format. Use YYYY-MM-DD."
                }), 400

        except ValueError:
            return jsonify({
                "error": "Invalid date. Use YYYY-MM-DD."
            }), 400

    connection = None

    try:

        connection = get_db_connection()
        cursor = connection.cursor()

        # =================================================
        # IMPORTANT:
        # All "today" calculations use AFRICA/NAIROBI.
        #
        # This prevents Railway/PostgreSQL's server timezone
        # from changing which business day a transaction
        # belongs to.
        # =================================================

        nairobi_today_sql = """
            (CURRENT_TIMESTAMP AT TIME ZONE 'Africa/Nairobi')::date
        """

        # =================================================
        # DETERMINE DATE FILTER
        # =================================================

        if start_date and end_date:

            # -------------------------------------------------
            # Custom inclusive date range
            # -------------------------------------------------

            date_condition = """
                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date
                BETWEEN %s AND %s
            """

            expense_date_condition = """
                e.expense_date BETWEEN %s AND %s
            """

            date_params = [start_date, end_date]
            expense_date_params = [start_date, end_date]

            response_period = "custom_range"

        elif selected_date:

            if report_date.isoformat() != selected_date:
                return jsonify({
                    "error": "Invalid date format. Use YYYY-MM-DD."
                }), 400

            # -------------------------------------------------
            # Specific date selected from calendar
            # -------------------------------------------------

            date_condition = """
                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date = %s
            """

            expense_date_condition = """
                e.expense_date = %s
            """

            date_params = [selected_date]
            expense_date_params = [selected_date]

            response_period = "selected_date"

        elif period == "daily":

            # -------------------------------------------------
            # Today in Kenya
            # -------------------------------------------------

            date_condition = f"""
                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date =
                {nairobi_today_sql}
            """

            expense_date_condition = f"""
                e.expense_date =
                {nairobi_today_sql}
            """

            date_params = []
            expense_date_params = []

            response_period = "daily"

        elif period == "weekly":

            # -------------------------------------------------
            # Current week in Kenya
            # -------------------------------------------------

            date_condition = f"""
                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date >=
                DATE_TRUNC(
                    'week',
                    {nairobi_today_sql}
                )::date

                AND

                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date <
                (
                    DATE_TRUNC(
                        'week',
                        {nairobi_today_sql}
                    ) + INTERVAL '1 week'
                )::date
            """

            expense_date_condition = f"""
                e.expense_date >=
                DATE_TRUNC(
                    'week',
                    {nairobi_today_sql}
                )::date

                AND

                e.expense_date <
                (
                    DATE_TRUNC(
                        'week',
                        {nairobi_today_sql}
                    ) + INTERVAL '1 week'
                )::date
            """

            date_params = []
            expense_date_params = []

            response_period = "weekly"

        elif period == "monthly":

            # -------------------------------------------------
            # Current month in Kenya
            # -------------------------------------------------

            date_condition = f"""
                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date >=
                DATE_TRUNC(
                    'month',
                    {nairobi_today_sql}
                )::date

                AND

                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date <
                (
                    DATE_TRUNC(
                        'month',
                        {nairobi_today_sql}
                    ) + INTERVAL '1 month'
                )::date
            """

            expense_date_condition = f"""
                e.expense_date >=
                DATE_TRUNC(
                    'month',
                    {nairobi_today_sql}
                )::date

                AND

                e.expense_date <
                (
                    DATE_TRUNC(
                        'month',
                        {nairobi_today_sql}
                    ) + INTERVAL '1 month'
                )::date
            """

            date_params = []
            expense_date_params = []

            response_period = "monthly"

        elif period == "annually":

            # -------------------------------------------------
            # Current year in Kenya
            # -------------------------------------------------

            date_condition = f"""
                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date >=
                DATE_TRUNC(
                    'year',
                    {nairobi_today_sql}
                )::date

                AND

                (s.sale_date AT TIME ZONE 'Africa/Nairobi')::date <
                (
                    DATE_TRUNC(
                        'year',
                        {nairobi_today_sql}
                    ) + INTERVAL '1 year'
                )::date
            """

            expense_date_condition = f"""
                e.expense_date >=
                DATE_TRUNC(
                    'year',
                    {nairobi_today_sql}
                )::date

                AND

                e.expense_date <
                (
                    DATE_TRUNC(
                        'year',
                        {nairobi_today_sql}
                    ) + INTERVAL '1 year'
                )::date
            """

            date_params = []
            expense_date_params = []

            response_period = "annually"

        else:

            # -------------------------------------------------
            # ALL RECORDS
            # -------------------------------------------------

            date_condition = """
                TRUE
            """

            expense_date_condition = """
                TRUE
            """

            date_params = []
            expense_date_params = []

            response_period = "all"

        # =================================================
        # SALES + PROFIT SUMMARY
        # =================================================

        sales_query = f"""
            SELECT
                COUNT(DISTINCT s.id) AS total_sales,

                COALESCE(
                    SUM(si.subtotal),
                    0
                ) AS sales_revenue,

                COALESCE(
                    SUM(
                        CASE
                            WHEN s.payment_method = 'CASH'
                            THEN si.subtotal
                            ELSE 0
                        END
                    ),
                    0
                ) AS cash_sales,

                COALESCE(
                    SUM(
                        CASE
                            WHEN s.payment_method = 'MPESA'
                            THEN si.subtotal
                            ELSE 0
                        END
                    ),
                    0
                ) AS mpesa_sales,

                COALESCE(
                    SUM(si.quantity * si.buying_price),
                    0
                ) AS cost_of_goods_sold

            FROM sales s

            LEFT JOIN sale_items si
                ON s.id = si.sale_id

            WHERE
                {date_condition}

                AND s.delivery_status = 'RELEASED';
        """

        cursor.execute(
            sales_query,
            date_params
        )

        sales_data = cursor.fetchone()

        total_sales = sales_data[0]
        sales_revenue = sales_data[1]
        cash_sales = sales_data[2]
        mpesa_sales = sales_data[3]
        cost_of_goods_sold = sales_data[4]

        # =================================================
        # EXPENSE SUMMARY
        # =================================================

        expense_query = f"""
            SELECT
                COUNT(*) AS total_expenses,

                COALESCE(
                    SUM(e.amount),
                    0
                ) AS total_expenses_amount

            FROM expenses e

            WHERE
                {expense_date_condition};
        """

        cursor.execute(
            expense_query,
            expense_date_params
        )

        expense_data = cursor.fetchone()

        total_expenses = expense_data[0]
        total_expenses_amount = expense_data[1]

        # =================================================
        # PROFIT CALCULATIONS
        # =================================================

        gross_profit = (
            sales_revenue
            - cost_of_goods_sold
        )

        net_profit = (
            gross_profit
            - total_expenses_amount
        )

        # =================================================
        # SALES BY EMPLOYEE
        # =================================================

        sales_employee_query = f"""
            SELECT
                emp.id,
                emp.full_name,

                COUNT(DISTINCT s.id)
                    AS number_of_sales,

                COALESCE(
                    SUM(si.subtotal),
                    0
                ) AS total_sales_amount

            FROM employees emp

            LEFT JOIN sales s
                ON emp.id = s.employee_id

                AND {date_condition}

                AND s.delivery_status = 'RELEASED'

            LEFT JOIN sale_items si
                ON s.id = si.sale_id

            GROUP BY
                emp.id,
                emp.full_name

            ORDER BY
                total_sales_amount DESC;
        """

        cursor.execute(
            sales_employee_query,
            date_params
        )

        employee_rows = cursor.fetchall()

        sales_by_employee = []

        for row in employee_rows:

            sales_by_employee.append({
                "employee_id": row[0],
                "employee_name": row[1],
                "number_of_sales": row[2],
                "total_sales_amount": str(row[3])
            })

        # =================================================
        # EXPENSES BY EMPLOYEE
        # =================================================

        expense_employee_query = f"""
            SELECT
                emp.id,
                emp.full_name,

                COUNT(e.id)
                    AS number_of_expenses,

                COALESCE(
                    SUM(e.amount),
                    0
                ) AS total_expense_amount

            FROM employees emp

            LEFT JOIN expenses e
                ON emp.id = e.created_by_employee_id

                AND {expense_date_condition}

            GROUP BY
                emp.id,
                emp.full_name

            ORDER BY
                total_expense_amount DESC;
        """

        cursor.execute(
            expense_employee_query,
            expense_date_params
        )

        expense_employee_rows = cursor.fetchall()

        expenses_by_employee = []

        for row in expense_employee_rows:

            expenses_by_employee.append({
                "employee_id": row[0],
                "employee_name": row[1],
                "number_of_expenses": row[2],
                "total_expense_amount": str(row[3])
            })

        # =================================================
        # RESPONSE
        # =================================================

        return jsonify({

            "period": response_period,

            "selected_date":
                selected_date.isoformat()
                if selected_date
                else None,

            "start_date":
                start_date.isoformat()
                if start_date
                else None,

            "end_date":
                end_date.isoformat()
                if end_date
                else None,

            "summary": {

                "total_sales":
                    total_sales,

                "sales_revenue":
                    str(sales_revenue),

                "cash_sales":
                    str(cash_sales),

                "mpesa_sales":
                    str(mpesa_sales),

                "cost_of_goods_sold":
                    str(cost_of_goods_sold),

                "gross_profit":
                    str(gross_profit),

                "total_expenses":
                    total_expenses,

                "total_expense_amount":
                    str(total_expenses_amount),

                "net_profit":
                    str(net_profit)
            },

            "sales_by_employee":
                sales_by_employee,

            "expenses_by_employee":
                expenses_by_employee
        })

    except Exception as e:

        print(
            "REPORT ERROR:",
            type(e).__name__,
            str(e)
        )

        return jsonify({
            "error": "Could not generate report."
        }), 500

    finally:

        if connection:
            connection.close()


@reports_routes.route("/api/reports/stock-transactions", methods=["GET"])
def stock_transactions_report():

    if not admin_required():
        return jsonify({
            "error": "Admin access required."
        }), 403

    period = request.args.get("period", "daily")
    selected_date = request.args.get("date")

    valid_periods = [
        "daily",
        "weekly",
        "monthly",
        "annually",
        "all"
    ]

    if period not in valid_periods:
        return jsonify({
            "error": "Invalid report period."
        }), 400

    # =====================================================
    # CUSTOM DATE RANGE VALIDATION
    # =====================================================

    start_date, end_date, date_range_error = (
        get_report_date_range()
    )

    if date_range_error:
        return jsonify({
            "error": date_range_error
        }), 400

    if start_date and selected_date:
        return jsonify({
            "error": (
                "Use either a single date or a custom "
                "date range, not both."
            )
        }), 400

    connection = get_db_connection()

    try:

        with connection.cursor() as cursor:

            # =====================================================
            # DATE CONDITION
            # =====================================================

            if start_date and end_date:

                date_condition = """
                    (
                        st.transaction_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date BETWEEN %s AND %s
                """

                date_params = (
                    start_date,
                    end_date
                )

                response_period = "custom_range"

            elif selected_date:

                try:
                    report_date = datetime.strptime(
                        selected_date,
                        "%Y-%m-%d"
                    ).date()

                except ValueError:

                    return jsonify({
                        "error": "Invalid date format."
                    }), 400

                date_condition = """
                    (
                        st.transaction_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date = %s
                """

                date_params = (
                    report_date,
                )

                response_period = "selected_date"

            elif period == "daily":

                date_condition = """
                    (
                        st.transaction_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date =
                    (
                        CURRENT_TIMESTAMP
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date
                """

                date_params = ()
                response_period = period

            elif period == "weekly":

                date_condition = """
                    (
                        st.transaction_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date
                    BETWEEN
                    (
                        (
                            CURRENT_TIMESTAMP
                            AT TIME ZONE 'Africa/Nairobi'
                        )::date
                        -
                        EXTRACT(
                            DOW FROM
                            (
                                CURRENT_TIMESTAMP
                                AT TIME ZONE 'Africa/Nairobi'
                            )::date
                        )::integer
                    )
                    AND
                    (
                        CURRENT_TIMESTAMP
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date
                """

                date_params = ()
                response_period = period

            elif period == "monthly":

                date_condition = """
                    (
                        st.transaction_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date
                    BETWEEN
                    DATE_TRUNC(
                        'month',
                        (
                            CURRENT_TIMESTAMP
                            AT TIME ZONE 'Africa/Nairobi'
                        )::date
                    )::date
                    AND
                    (
                        CURRENT_TIMESTAMP
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date
                """

                date_params = ()
                response_period = period

            elif period == "annually":

                date_condition = """
                    (
                        st.transaction_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date
                    BETWEEN
                    DATE_TRUNC(
                        'year',
                        (
                            CURRENT_TIMESTAMP
                            AT TIME ZONE 'Africa/Nairobi'
                        )::date
                    )::date
                    AND
                    (
                        CURRENT_TIMESTAMP
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date
                """

                date_params = ()
                response_period = period

            else:

                date_condition = "TRUE"
                date_params = ()
                response_period = period

            # =====================================================
            # STOCK TRANSACTIONS
            # =====================================================

            cursor.execute(
                f"""
                    SELECT
                        st.id,
                        st.product_id,
                        p.product_name,
                        st.employee_id,
                        e.full_name,
                        st.admin_id,
                        a.full_name,
                        st.transaction_type,
                        st.quantity,
                        st.previous_quantity,
                        st.new_quantity,
                        st.reason,
                        st.transaction_date

                    FROM stock_transactions st

                    JOIN products p
                        ON st.product_id = p.id

                    LEFT JOIN employees e
                        ON st.employee_id = e.id

                    LEFT JOIN admins a
                        ON st.admin_id = a.id

                    WHERE {date_condition}

                    ORDER BY
                        st.transaction_date DESC,
                        st.id DESC;
                """,
                date_params
            )

            transactions = cursor.fetchall()

        return jsonify({
            "period": response_period,

            "selected_date": (
                report_date.isoformat()
                if selected_date and not start_date
                else None
            ),

            "start_date": (
                start_date.isoformat()
                if start_date
                else None
            ),

            "end_date": (
                end_date.isoformat()
                if end_date
                else None
            ),

            "transactions": [

                {
                    "id": transaction[0],

                    "product_id":
                        transaction[1],

                    "product_name":
                        transaction[2],

                    "employee_id":
                        transaction[3],

                    "employee_name":
                        transaction[4],

                    "admin_id":
                        transaction[5],

                    "admin_name":
                        transaction[6],

                    "transaction_type":
                        transaction[7],

                    "quantity":
                        str(transaction[8]),

                    "previous_quantity":
                        str(transaction[9]),

                    "new_quantity":
                        str(transaction[10]),

                    "reason":
                        transaction[11],

                    "transaction_date":
                        transaction[12].isoformat()
                        if transaction[12]
                        else None
                }

                for transaction in transactions
            ]
        })

    except Exception as e:

        print(
            "STOCK TRANSACTIONS REPORT ERROR:",
            type(e).__name__,
            str(e)
        )

        return jsonify({
            "error":
                "Could not load stock transactions."
        }), 500

    finally:

        connection.close()


           

# =========================================================
# PRICE REVIEW REPORT
# =========================================================


@reports_routes.route(
    "/api/reports/price-review",
    methods=["GET"]
)
def price_review_report():

    if not admin_required():
        return jsonify({
            "error": "Admin access required."
        }), 403

    period = request.args.get(
        "period",
        "daily"
    ).lower()

    valid_periods = [
        "daily",
        "weekly",
        "monthly",
        "annually",
        "all"
    ]

    if period not in valid_periods:
        return jsonify({
            "error": "Invalid report period."
        }), 400

    # =====================================================
    # CUSTOM DATE RANGE VALIDATION
    # =====================================================

    start_date, end_date, date_range_error = (
        get_report_date_range()
    )

    if date_range_error:
        return jsonify({
            "error": date_range_error
        }), 400

    # =====================================================
    # SINGLE DATE VALIDATION
    # =====================================================

    selected_date = request.args.get("date")

    if start_date and selected_date:
        return jsonify({
            "error": (
                "Use either a single date or a custom "
                "date range, not both."
            )
        }), 400

    if selected_date:
        try:
            selected_date = datetime.strptime(
                selected_date,
                "%Y-%m-%d"
            ).date()

            if selected_date.isoformat() != request.args.get("date"):
                return jsonify({
                    "error": "Invalid date format. Use YYYY-MM-DD."
                }), 400

        except ValueError:
            return jsonify({
                "error": "Invalid date. Use YYYY-MM-DD."
            }), 400

    connection = None

    try:
        connection = get_db_connection()

        with connection.cursor() as cursor:

            nairobi_today_sql = """
                (
                    CURRENT_TIMESTAMP
                    AT TIME ZONE 'Africa/Nairobi'
                )::date
            """

            # ---------------------------------------------
            # DATE FILTER
            # ---------------------------------------------

            if start_date and end_date:

                date_condition = """
                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date BETWEEN %s AND %s
                """

                date_params = (
                    start_date,
                    end_date
                )

                response_period = "custom_range"

            elif selected_date:

                date_condition = """
                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date = %s
                """

                date_params = (selected_date,)

                response_period = "selected_date"

            elif period == "daily":

                date_condition = f"""
                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date = {nairobi_today_sql}
                """

                date_params = ()
                response_period = period

            elif period == "weekly":

                date_condition = f"""
                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date >=
                    DATE_TRUNC(
                        'week',
                        {nairobi_today_sql}
                    )::date

                    AND

                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date <
                    (
                        DATE_TRUNC(
                            'week',
                            {nairobi_today_sql}
                        ) + INTERVAL '1 week'
                    )::date
                """

                date_params = ()
                response_period = period

            elif period == "monthly":

                date_condition = f"""
                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date >=
                    DATE_TRUNC(
                        'month',
                        {nairobi_today_sql}
                    )::date

                    AND

                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date <
                    (
                        DATE_TRUNC(
                            'month',
                            {nairobi_today_sql}
                        ) + INTERVAL '1 month'
                    )::date
                """

                date_params = ()
                response_period = period

            elif period == "annually":

                date_condition = f"""
                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date >=
                    DATE_TRUNC(
                        'year',
                        {nairobi_today_sql}
                    )::date

                    AND

                    (
                        s.sale_date
                        AT TIME ZONE 'Africa/Nairobi'
                    )::date <
                    (
                        DATE_TRUNC(
                            'year',
                            {nairobi_today_sql}
                        ) + INTERVAL '1 year'
                    )::date
                """

                date_params = ()
                response_period = period

            else:

                date_condition = "TRUE"
                date_params = ()
                response_period = period

            # ---------------------------------------------
            # PRICE ADJUSTMENTS
            # ---------------------------------------------

            cursor.execute(
                f"""
                    SELECT
                        s.id,

                        s.receipt_number,

                        s.receipt_type,

                        rb.book_number,

                        rb.book_year,

                        rb.number_width,

                        (
                            s.sale_date
                            AT TIME ZONE 'Africa/Nairobi'
                        ) AS local_sale_date,

                        p.product_name,

                        e.full_name,

                        si.quantity,

                        si.original_selling_price,

                        si.selling_price AS actual_selling_price,

                        si.subtotal,

                        si.buying_price,

                        (
                            si.selling_price
                            - si.original_selling_price
                        ) AS difference_per_unit

                    FROM sales s

                    JOIN sale_items si
                        ON s.id = si.sale_id

                    JOIN products p
                        ON si.product_id = p.id

                    JOIN employees e
                        ON s.employee_id = e.id

                    LEFT JOIN receipt_books rb
                        ON s.receipt_book_id = rb.id

                    WHERE
                        {date_condition}

                        AND s.delivery_status = 'RELEASED'

                        AND si.original_selling_price IS NOT NULL

                        AND si.selling_price
                            <> si.original_selling_price

                    ORDER BY
                        s.sale_date DESC,
                        s.id DESC,
                        si.id DESC;
                """,
                date_params
            )

            rows = cursor.fetchall()

            price_reviews = []

            for row in rows:

                (
                    sale_id,
                    receipt_number,
                    receipt_type,
                    book_number,
                    book_year,
                    number_width,
                    sale_date,
                    product_name,
                    employee_name,
                    quantity,
                    original_price,
                    actual_price,
                    subtotal,
                    buying_cost,
                    difference_per_unit
                ) = row

                # -----------------------------------------
                # RECEIPT REFERENCE
                # -----------------------------------------

                if receipt_type == "MANUAL":

                    receipt_reference = (
                        f"{book_year}/"
                        f"{book_number}/"
                        f"{str(receipt_number).zfill(number_width)}"
                    )

                else:

                    receipt_reference = (
                        f"SYS-{receipt_number}"
                    )

                profit = subtotal - (quantity * buying_cost)

                price_reviews.append({

                    "sale_id": sale_id,

                    "receipt_date": (
                        receipt_reference
                        + " / "
                        + sale_date.strftime("%d %b %Y")
                    ),

                    "product": product_name,

                    "recorded_by": employee_name,

                    "quantity": str(quantity),

                    "original_selling_price": str(
                        original_price
                    ),

                    "employee_entered_price": str(
                        actual_price
                    ),

                    "subtotal": str(subtotal),

                    "buying_cost": str(
                        buying_cost
                    ),

                    "profit": str(profit),

                    "difference_per_unit": str(
                        difference_per_unit
                    )

                })

        return jsonify({

            "period": response_period,

            "selected_date": (
                selected_date.isoformat()
                if selected_date
                else None
            ),

            "start_date": (
                start_date.isoformat()
                if start_date
                else None
            ),

            "end_date": (
                end_date.isoformat()
                if end_date
                else None
            ),

            "price_reviews": price_reviews,

            "total_records": len(price_reviews)

        }), 200

    except Exception as e:

        print(
            "PRICE REVIEW REPORT ERROR:",
            type(e).__name__,
            str(e)
        )

        return jsonify({
            "error": "Could not load price review report."
        }), 500

    finally:

        if connection:
            connection.close()


# =========================================================
# REPORT PAGE
# =========================================================

@reports_routes.route("/reports")
def reports_page():

    if not admin_required():
        return "Admin access required.", 403

    return render_template("reports.html")


    
