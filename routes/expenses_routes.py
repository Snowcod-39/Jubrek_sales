from decimal import Decimal, InvalidOperation
from datetime import date
from flask import Blueprint, request, jsonify, session, render_template

from db import get_db_connection

expenses_routes = Blueprint("expenses_routes", __name__)

# =========================================================
# ADD EXPENSE
# =========================================================

@expenses_routes.route("/api/expenses", methods=["POST"])
def add_expense():
    if "user_id" not in session:
        return jsonify({
            "error": "Login required."
        }), 401

    if session.get("role") not in ["ADMIN", "EMPLOYEE"]:
        return jsonify({
            "error": "Invalid user role."
        }), 403

    data = request.get_json()

    if not data:
        return jsonify({
            "error": "No data provided."
        }), 400

    description = data.get("description")
    amount = data.get("amount")
    expense_date = data.get("expense_date")
    expense_type = data.get("expense_type")

    # -----------------------------------------------------
    # VALIDATION
    # -----------------------------------------------------

    if not description or not str(description).strip():
        return jsonify({
            "error": "Description is required."
        }), 400

    description = str(description).strip()

    if amount is None:
        return jsonify({
            "error": "Amount is required."
        }), 400

    if not expense_date:
        return jsonify({
            "error": "Expense date is required."
        }), 400

    if expense_type not in [
        "JUBREK_ENTERPRISES",
        "ADDITIONAL_EXPENSES",
        "SUPPLIER_DEBT"
    ]:
        return jsonify({
            "error": "Invalid expense type."
        }), 400

    try:
        amount = Decimal(str(amount))
    except (ValueError, TypeError, InvalidOperation):
        return jsonify({
            "error": "Invalid amount."
        }), 400

    if amount <= 0:
        return jsonify({
            "error": "Amount must be greater than zero."
        }), 400

    try:
        expense_date = date.fromisoformat(str(expense_date))
    except (ValueError, TypeError):
        return jsonify({
            "error": "Invalid expense date. Use YYYY-MM-DD."
        }), 400

    connection = None

    try:
        connection = get_db_connection()

        with connection.cursor() as cursor:
            created_by_admin_id = None
            created_by_employee_id = None

            if session.get("role") == "ADMIN":
                created_by_admin_id = session["user_id"]

            elif session.get("role") == "EMPLOYEE":
                created_by_employee_id = session["user_id"]

            cursor.execute(
                """
                INSERT INTO expenses
                (
                    description,
                    amount,
                    expense_date,
                    expense_type,
                    created_by_admin_id,
                    created_by_employee_id,
                    is_released
                )
                VALUES
                (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    FALSE
                )
                RETURNING id;
                """,
                (
                    description,
                    amount,
                    expense_date,
                    expense_type,
                    created_by_admin_id,
                    created_by_employee_id
                )
            )

            expense_id = cursor.fetchone()[0]

        connection.commit()

        return jsonify({
            "message": "Expense added successfully.",
            "expense_id": expense_id,
            "description": description,
            "amount": str(amount),
            "expense_date": expense_date.isoformat(),
            "expense_type": expense_type
        }), 201

    except Exception as e:
        if connection:
            connection.rollback()

        print("EXPENSE ADD ERROR:", type(e).__name__, str(e))

        return jsonify({
            "error": "Could not add expense."
        }), 500

    finally:
        if connection:
            connection.close()


# =========================================================
# GET EXPENSES
# =========================================================

@expenses_routes.route("/api/expenses", methods=["GET"])
def get_expenses():
    if "user_id" not in session:
        return jsonify({
            "error": "Login required."
        }), 401

    role = session.get("role")

    if role not in ["ADMIN", "EMPLOYEE"]:
        return jsonify({
            "error": "Invalid user role."
        }), 403

    selected_date = request.args.get("date")

    if selected_date:
        try:
            selected_date = date.fromisoformat(str(selected_date))
        except (ValueError, TypeError):
            return jsonify({
                "error": "Invalid date. Use YYYY-MM-DD."
            }), 400

    connection = None

    try:
        connection = get_db_connection()

        with connection.cursor() as cursor:
            # =================================================
            # EMPLOYEE
            # =================================================
            if role == "EMPLOYEE":
                if selected_date:
                    cursor.execute(
                        """
                        SELECT
                            e.id,
                            e.description,
                            e.amount,
                            e.expense_date,
                            e.created_at,

                            COALESCE(
                                e.expense_type,
                                'JUBREK_ENTERPRISES'
                            ) AS expense_type,

                            CASE
                                WHEN e.created_by_employee_id IS NOT NULL
                                THEN emp.full_name

                                WHEN e.created_by_admin_id IS NOT NULL
                                THEN adm.full_name

                                ELSE 'Unknown'
                            END AS created_by,

                            CASE
                                WHEN e.created_by_employee_id IS NOT NULL
                                THEN 'EMPLOYEE'

                                WHEN e.created_by_admin_id IS NOT NULL
                                THEN 'ADMIN'

                                ELSE 'UNKNOWN'
                            END AS created_by_role,
                            e.is_released

                        FROM expenses e

                        LEFT JOIN employees emp
                            ON e.created_by_employee_id = emp.id

                        LEFT JOIN admins adm
                            ON e.created_by_admin_id = adm.id

                        WHERE e.created_by_employee_id = %s
                          AND e.expense_date = %s

                        ORDER BY
                            e.id DESC;
                        """,
                        (
                            session["user_id"],
                            selected_date
                        )
                    )
                else:
                    cursor.execute(
                        """
                        SELECT
                            e.id,
                            e.description,
                            e.amount,
                            e.expense_date,
                            e.created_at,

                            COALESCE(
                                e.expense_type,
                                'JUBREK_ENTERPRISES'
                            ) AS expense_type,

                            CASE
                                WHEN e.created_by_employee_id IS NOT NULL
                                THEN emp.full_name

                                WHEN e.created_by_admin_id IS NOT NULL
                                THEN adm.full_name

                                ELSE 'Unknown'
                            END AS created_by,

                            CASE
                                WHEN e.created_by_employee_id IS NOT NULL
                                THEN 'EMPLOYEE'

                                WHEN e.created_by_admin_id IS NOT NULL
                                THEN 'ADMIN'

                                ELSE 'UNKNOWN'
                            END AS created_by_role,
                            e.is_released

                        FROM expenses e

                        LEFT JOIN employees emp
                            ON e.created_by_employee_id = emp.id

                        LEFT JOIN admins adm
                            ON e.created_by_admin_id = adm.id

                        WHERE e.created_by_employee_id = %s

                        ORDER BY
                            e.expense_date DESC,
                            e.id DESC;
                        """,
                        (
                            session["user_id"],
                        )
                    )

            # =================================================
            # ADMIN
            # =================================================
            else:
                if selected_date:
                    cursor.execute(
                        """
                        SELECT
                            e.id,
                            e.description,
                            e.amount,
                            e.expense_date,
                            e.created_at,

                            COALESCE(
                                e.expense_type,
                                'JUBREK_ENTERPRISES'
                            ) AS expense_type,

                            CASE
                                WHEN e.created_by_employee_id IS NOT NULL
                                THEN emp.full_name

                                WHEN e.created_by_admin_id IS NOT NULL
                                THEN adm.full_name

                                ELSE 'Unknown'
                            END AS created_by,

                            CASE
                                WHEN e.created_by_employee_id IS NOT NULL
                                THEN 'EMPLOYEE'

                                WHEN e.created_by_admin_id IS NOT NULL
                                THEN 'ADMIN'

                                ELSE 'UNKNOWN'
                            END AS created_by_role,
                            e.is_released

                        FROM expenses e

                        LEFT JOIN employees emp
                            ON e.created_by_employee_id = emp.id

                        LEFT JOIN admins adm
                            ON e.created_by_admin_id = adm.id

                        WHERE e.expense_date = %s

                        ORDER BY
                            e.id DESC;
                        """,
                        (
                            selected_date,
                        )
                    )
                else:
                    cursor.execute(
                        """
                        SELECT
                            e.id,
                            e.description,
                            e.amount,
                            e.expense_date,
                            e.created_at,

                            COALESCE(
                                e.expense_type,
                                'JUBREK_ENTERPRISES'
                            ) AS expense_type,

                            CASE
                                WHEN e.created_by_employee_id IS NOT NULL
                                THEN emp.full_name

                                WHEN e.created_by_admin_id IS NOT NULL
                                THEN adm.full_name

                                ELSE 'Unknown'
                            END AS created_by,

                            CASE
                                WHEN e.created_by_employee_id IS NOT NULL
                                THEN 'EMPLOYEE'

                                WHEN e.created_by_admin_id IS NOT NULL
                                THEN 'ADMIN'

                                ELSE 'UNKNOWN'
                            END AS created_by_role,
                            e.is_released

                        FROM expenses e

                        LEFT JOIN employees emp
                            ON e.created_by_employee_id = emp.id

                        LEFT JOIN admins adm
                            ON e.created_by_admin_id = adm.id

                        ORDER BY
                            e.expense_date DESC,
                            e.id DESC;
                        """
                    )

            rows = cursor.fetchall()

        # -----------------------------------------------------
        # FORMAT RESPONSE
        # -----------------------------------------------------
        expenses = []
        total_amount = Decimal("0.00")
        outstanding_debt_total = Decimal("0.00")

        for row in rows:
            amount = Decimal(str(row[2]))
            expense_type = row[5]
            is_released = row[8]

            if expense_type == "SUPPLIER_DEBT":
                if not is_released:
                    outstanding_debt_total += amount 
            else:
                total_amount += amount   


            expenses.append({
                "id": row[0],
                "description": row[1],
                "amount": str(amount),
                "expense_date": row[3].isoformat() if row[3] else None,
                "created_at": row[4].isoformat() if row[4] else None,
                "expense_type": row[5],
                "created_by": row[6],
                "created_by_role": row[7],
                "is_released": is_released
            })

        return jsonify({
            "expenses": expenses,
            "total_amount": str(total_amount),
            "outstanding_debt_total": str(outstanding_debt_total),
            "selected_date": (
                selected_date.isoformat()
                if selected_date
                else None
            )
        })

    except Exception as e:
        print("EXPENSE GET ERROR:", type(e).__name__, str(e))

        return jsonify({
            "error": "Could not load expenses."
        }), 500

    finally:
        if connection:
            connection.close()



 # =========================================================
# RELEASE SUPPLIER DEBT
# ADMIN ONLY
# =========================================================

@expenses_routes.route(
    "/api/expenses/<int:expense_id>/release",
    methods=["POST"]
)
def release_supplier_debt(expense_id):

    if "user_id" not in session:
        return jsonify({"error": "Login required."}), 401

    if session.get("role") != "ADMIN":
        return jsonify({"error": "Admin access required."}), 403

    connection = None

    try:
        connection = get_db_connection()

        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE expenses
                SET is_released = TRUE,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                  AND expense_type = 'SUPPLIER_DEBT'
                  AND is_released = FALSE
                RETURNING id, description, amount;
                """,
                (expense_id,)
            )

            debt = cursor.fetchone()

            if not debt:
                connection.rollback()
                return jsonify({
                    "error": "Supplier debt not found or already released."
                }), 404

        connection.commit()

        return jsonify({
            "message": "Supplier debt marked as paid.",
            "expense_id": debt[0],
            "description": debt[1],
            "amount": str(debt[2]),
            "is_released": True
        }), 200

    except Exception as e:
        if connection:
            connection.rollback()

        print("SUPPLIER DEBT RELEASE ERROR:", type(e).__name__, str(e))

        return jsonify({
            "error": "Could not release supplier debt."
        }), 500

    finally:
        if connection:
            connection.close()           

# =========================================================
# DELETE EXPENSE
# ADMIN ONLY
# =========================================================

@expenses_routes.route(
    "/api/expenses/<int:expense_id>",
    methods=["DELETE"]
)
def delete_expense(expense_id):

    # -----------------------------------------------------
    # ADMIN CHECK
    # -----------------------------------------------------

    if "user_id" not in session:
        return jsonify({
            "error": "Login required."
        }), 401

    if session.get("role") != "ADMIN":
        return jsonify({
            "error": "Admin access required."
        }), 403

    connection = None

    try:
        connection = get_db_connection()

        with connection.cursor() as cursor:

            # -------------------------------------------------
            # CHECK THAT EXPENSE EXISTS
            # -------------------------------------------------

            cursor.execute(
                """
                SELECT
                    id,
                    description,
                    amount,
                    expense_date
                FROM expenses
                WHERE id = %s;
                """,
                (expense_id,)
            )

            expense = cursor.fetchone()

            if not expense:
                return jsonify({
                    "error": "Expense not found."
                }), 404

            # -------------------------------------------------
            # DELETE EXPENSE
            # -------------------------------------------------

            cursor.execute(
                """
                DELETE FROM expenses
                WHERE id = %s;
                """,
                (expense_id,)
            )

        connection.commit()

        return jsonify({
            "message": "Expense deleted successfully.",
            "expense_id": expense_id
        }), 200

    except Exception as e:

        if connection:
            connection.rollback()

        print(
            "EXPENSE DELETE ERROR:",
            type(e).__name__,
            str(e)
        )

        return jsonify({
            "error": "Could not delete expense."
        }), 500

    finally:

        if connection:
            connection.close()
# =========================================================
# EXPENSE PAGE
# =========================================================

@expenses_routes.route("/expenses")
def expenses_page():
    if "user_id" not in session:
        return "Login required.", 401

    return render_template("expenses.html")