module controller_fsm (
    input  wire       clk,
    input  wire       reset,
    input  wire       start,
    input  wire [1:0] opcode,
    input  wire       div_done,
    input  wire       div_error,

    output reg        add_en,
    output reg        sub_en,
    output reg        mul_en,
    output reg        div_en,
    output reg        load_en,
    output reg        done,
    output reg        error
);

    // States
    localparam IDLE     = 3'd0;
    localparam LOAD     = 3'd1;
    localparam ADD      = 3'd2;
    localparam SUB      = 3'd3;
    localparam MUL      = 3'd4;
    localparam DIV_RUN  = 3'd5;
    localparam DONE     = 3'd6;

    reg [2:0] state, next_state;

    //////////////////////////////////////////////////////
    // State Register
    //////////////////////////////////////////////////////
    always @(posedge clk or posedge reset) begin
        if (reset)
            state <= IDLE;
        else
            state <= next_state;
    end

    //////////////////////////////////////////////////////
    // Next State Logic
    //////////////////////////////////////////////////////
    always @(*) begin
        next_state = state;

        case (state)

            IDLE:
                if (start)
                    next_state = LOAD;

            LOAD:
                case (opcode)
                    2'b00: next_state = ADD;
                    2'b01: next_state = SUB;
                    2'b10: next_state = DIV_RUN;
                    2'b11: next_state = MUL;
                    default: next_state = IDLE;
                endcase

            ADD: next_state = DONE;
            SUB: next_state = DONE;
            MUL: next_state = DONE;

            DIV_RUN:
                if (div_done)
                    next_state = DONE;

            DONE:
                if (!start)
                    next_state = IDLE;

            default:
                next_state = IDLE;
        endcase
    end

    //////////////////////////////////////////////////////
    // Output Logic
    //////////////////////////////////////////////////////
    always @(*) begin
        // Default outputs
        add_en  = 0;
        sub_en  = 0;
        mul_en  = 0;
        div_en  = 0;
        load_en = 0;
        done    = 0;
        error   = 0;

        case (state)

            LOAD:
                load_en = 1;

            ADD:
                add_en = 1;

            SUB:
                sub_en = 1;

            MUL:
                mul_en = 1;

            DIV_RUN:
                div_en = 1;

           DONE: begin
    done = 1;

    if (opcode == 2'b10)   // Only for DIV
        error = div_error;
    else
        error = 0;
end


        endcase
    end

endmodule
